"""Sequential constrained qLogEI vs Sobol, with evidence-preserving simulation cache."""
from __future__ import annotations
import argparse,hashlib,json,os,platform,subprocess,sys,time,warnings
from pathlib import Path
import numpy as np
import scipy
import torch,botorch,gpytorch
from scipy.special import ndtr
from botorch.models import SingleTaskGP,ModelListGP
from botorch.models.transforms.outcome import Standardize
from botorch.fit import fit_gpytorch_mll
from botorch.acquisition.logei import qLogExpectedImprovement
from botorch.acquisition.objective import GenericMCObjective
from botorch.sampling.normal import SobolQMCNormalSampler
from gpytorch.mlls import ExactMarginalLogLikelihood
SRC=Path(__file__).resolve().parents[1];ROOT=SRC.parent;sys.path.insert(0,str(SRC))
from validation import run_bat26_vsg_optimization as ev
OUT=ROOT/'outputs/analysis/bat26_vsg_cbo';PROTOCOL=OUT/'protocol.json';HIST=ROOT/'outputs/analysis/bat26_vsg_optimization/cases'
CONF=json.loads(ev.DESIGN.read_text());P=json.loads(PROTOCOL.read_text()); IDS=[s['id'] for s in CONF['scenarios']]
NAMES=['ac','dc','bess','frequency','modulation']; LOWER=np.array([2.,200.]);UPPER=np.array([160.,2500.])
torch.set_num_threads(1);torch.set_default_dtype(torch.double)

def provenance():
    # Hash all tracked model/control files and inherited validation dependencies,
    # plus this worker; no reliance on the shallow historical cache key.
    paths=[p for p in SRC.rglob('*.py') if 'validation' not in p.parts]
    paths += [SRC/'validation'/p for p in ('run_bat26_vsg_optimization.py','run_bat26_vsg_periodic.py','run_bat26_vsg_dynamic_regression.py','validate_objective2_small_signal_stability.py','validate_bat26_55_n1_profile.py','validate_bat26_55_pack_bus_gfm.py')]
    paths += [Path(__file__), ev.DESIGN, PROTOCOL]
    hashes={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(set(paths))}
    versions={'python':platform.python_version(),'numpy':np.__version__,'scipy':scipy.__version__,'torch':torch.__version__,'botorch':botorch.__version__,'gpytorch':gpytorch.__version__}
    manifest={'files':hashes,'versions':versions,'base_commit':P['base_commit']}
    manifest['fingerprint']=hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest();return manifest

def margin_one(r):
    z=r['metrics'];b=CONF['bounds']; v=r['pre_vdc_V']; s=r['scenario']; soh=s['qeff_Ah']/66
    ac=min((z['vac_min_V']-b['vac_min_V'])/5.5,(b['vac_max_V']-z['vac_max_V'])/5.5)
    dc=min((z['vdc_min_V']-b['vdc_min_V'])/17,(b['vdc_max_V']-z['vdc_max_V'])/17,1-z['vdc_excursion_V']/(.05*v))
    bess=min((z['soc_min']-.1)/.8,(.9-z['soc_max'])/.8,(soh-.5)/.5,(z['vpack_min_V']-240)/158.4,(398.4-z['vpack_max_V'])/158.4,1-z['pack_current_abs_A']/10,1-z['bus_current_abs_A']/20,1-z['bus_power_abs_W']/5000)
    if z['recovery_s'] is None:raise ValueError('recovery right-censored; objective not available')
    f=min(1-z['frequency_drop_Hz']/.5,1-z['recovery_s']/5)
    mod=1-z['modulation_max']/.95
    return np.array([ac,dc,bess,f,mod])

def aggregate(runs):
    if len(runs)!=4 or any(not r.get('horizon_complete',False) or r.get('objective') is None or 'metrics' not in r for r in runs):return None
    try: margins=np.min(np.stack([margin_one(r) for r in runs]),axis=0)
    except ValueError:return None
    return {'M':runs[0]['M'],'D':runs[0]['D'],'objective':float(max(r['objective'] for r in runs)),'margins':margins.tolist(),'feasible':all(r['status']=='FEASIBLE' for r in runs),'scenario_objectives':[r['objective'] for r in runs],'statuses':[r['status'] for r in runs]}

def history():
    result=[]
    for m,d in [(2,200),(2,1500),(20,200),(20,1500),(80,200),(80,1500),(80,2000),(120,1500),(120,2000)]:
        rs=[json.loads((HIST/f'{s}_M{m:g}_D{d:g}.json').read_text()) for s in IDS]; q=aggregate(rs)
        if q is None or not q['feasible']:raise ValueError(f'historical mismatch {m},{d}')
        result.append(q)
    return result

def fit_models(data):
    X=torch.tensor(np.asarray([(np.array([r['M'],r['D']])-LOWER)/(UPPER-LOWER) for r in data])); vals=np.array([[-r['objective'],*r['margins']] for r in data])
    means=vals.mean(axis=0);scales=np.maximum(vals.std(axis=0),1e-3);models=[]
    for k in range(vals.shape[1]):
        y=torch.tensor(((vals[:,k:k+1]-means[k])/scales[k])); noise=torch.full_like(y,1e-6)
        gp=SingleTaskGP(X,y,train_Yvar=noise,outcome_transform=None)
        with warnings.catch_warnings():
            warnings.simplefilter('ignore');fit_gpytorch_mll(ExactMarginalLogLikelihood(gp.likelihood,gp),optimizer_kwargs={'options':{'maxiter':100}})
        models.append(gp)
    return ModelListGP(*models),means,scales

def propose(data,iteration,excluded):
    torch.manual_seed(P['acquisition']['seed']+iteration);model,offset,scale=fit_models(data)
    best=max(-r['objective'] for r in data if r['feasible']);sampler=SobolQMCNormalSampler(sample_shape=torch.Size([128]),seed=P['acquisition']['seed']+iteration)
    objective=GenericMCObjective(lambda samples,X=None:samples[...,0]*scale[0]+offset[0]);constraints=[lambda samples,i=i:-(samples[...,i]*scale[i]+offset[i]) for i in range(1,6)]
    acq=qLogExpectedImprovement(model=model,best_f=best,sampler=sampler,objective=objective,constraints=constraints,eta=1e-3)
    engine=torch.quasirandom.SobolEngine(2,scramble=True,seed=P['acquisition']['seed']+iteration); pool=engine.draw(P['acquisition']['candidate_sobol_pool']).double()
    with torch.no_grad():
        values=torch.cat([acq(chunk.unsqueeze(-2)) for chunk in pool.split(256)]);post=model.posterior(pool)
        mean=post.mean.numpy()*scale+offset;std=np.sqrt(np.maximum(post.variance.numpy(),1e-30))*scale; pv=np.prod(ndtr(mean[:,1:]/std[:,1:]),axis=1)
    for pt in excluded:
        x=(np.array(pt)-LOWER)/(UPPER-LOWER);dist=np.linalg.norm(pool.numpy()-x,axis=1);values[torch.tensor(dist<1e-4)]=-torch.inf
    if not torch.isfinite(values).any():raise RuntimeError('No finite acquisition candidates')
    j=int(torch.argmax(values));point=LOWER+pool[j].numpy()*(UPPER-LOWER)
    return {'M':float(point[0]),'D':float(point[1]),'predicted_objective_mean':float(-mean[j,0]),'predicted_objective_std':float(std[j,0]),'predicted_margins_mean':dict(zip(NAMES,mean[j,1:].tolist())),'predicted_margins_std':dict(zip(NAMES,std[j,1:].tolist())),'independence_feasibility_probability':float(pv[j]),'log_acquisition':float(values[j]),'candidate_pool_seed':P['acquisition']['seed']+iteration},model

def tag(m,d):return hashlib.sha256(f'{m:.12g},{d:.12g}'.encode()).hexdigest()[:16]

def eval_case(m,d,scenario,refined=False):
    s=next(x for x in CONF['scenarios'] if x['id']==scenario);conf=json.loads(json.dumps(CONF))
    if refined:conf['solver'].update(rtol=2e-8,atol=2e-10,max_step_s=5e-5)
    man=provenance(); key=hashlib.sha256(json.dumps({'fingerprint':man['fingerprint'],'scenario':s,'M':m,'D':d,'solver':conf['solver']},sort_keys=True).encode()).hexdigest()
    folder=OUT/'evaluations';folder.mkdir(exist_ok=True);path=folder/(key+'.json')
    if path.exists():
        r=json.loads(path.read_text());assert r['cache_key']==key;return r
    try:
        r,arr=ev.run(s,m,d,conf);r.update(cache_key=key,model_fingerprint=man['fingerprint'],solver=conf['solver'],refined=refined,versions=man['versions'])
        if arr is not None:np.savez_compressed(folder/(key+'.npz'),signals=arr)
    except Exception as e:r={'scenario':s,'M':m,'D':d,'status':'BLOCKED_ERROR','error':repr(e),'cache_key':key,'model_fingerprint':man['fingerprint'],'solver':conf['solver'],'refined':refined}
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(r,indent=2)+'\n');os.replace(tmp,path);return r

def evaluate_pair(m,d):
    # Two process workers preserve process isolation of LSODA and use both CPUs.
    import concurrent.futures
    with concurrent.futures.ProcessPoolExecutor(max_workers=2) as ex:
        runs=list(ex.map(_case_args,[(m,d,s,False) for s in IDS]))
    return runs

def _case_args(x):return eval_case(*x)

def save(path,data):
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(data,indent=2)+'\n');os.replace(temp,path)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--suggest-only',action='store_true');ap.add_argument('--campaign',action='store_true');a=ap.parse_args();OUT.mkdir(exist_ok=True)
    man=provenance();save(OUT/'model_manifest.json',man);base=history();state_path=OUT/'campaign.json'
    if P['budget']['planned_cbo_pairs']+P['budget']['planned_sobol_pairs']>min(12,P['budget']['absolute_new_pair_cap']):raise ValueError('Pair budget exceeded')
    state=json.loads(state_path.read_text()) if state_path.exists() else {'fingerprint':man['fingerprint'],'initial':base,'cbo':[],'sobol':[]}
    if state['fingerprint']!=man['fingerprint']:raise RuntimeError('Model/config/version fingerprint changed; refuse stale cache')
    for method in ('cbo','sobol'):
        if state[method] and state[method][-1]['status']=='RUNNING':state[method].pop()
    data=base+[r['aggregate'] for r in state['cbo'] if r.get('aggregate') is not None]
    excluded=[(r['M'],r['D']) for r in base]+[(r['proposal']['M'],r['proposal']['D']) for r in state['cbo']]
    if a.suggest_only:
        suggestion,_=propose(data,len(state['cbo']),excluded);print(json.dumps(suggestion,indent=2));return
    if not a.campaign:return
    for i in range(len(state['cbo']),P['budget']['planned_cbo_pairs']):
        suggestion,_=propose(data,i,excluded);entry={'iteration':i+1,'proposal':suggestion,'status':'RUNNING'};state['cbo'].append(entry);save(state_path,state);print(json.dumps({'method':'CBO','iteration':i+1,'proposal':suggestion}),flush=True)
        runs=evaluate_pair(suggestion['M'],suggestion['D']);agg=aggregate(runs);entry.update(status='COMPLETE' if agg else 'BLOCKED',scenario_cache_keys=[r['cache_key'] for r in runs],scenario_statuses=[r['status'] for r in runs],aggregate=agg);save(state_path,state);print(json.dumps({'method':'CBO','iteration':i+1,'aggregate':agg,'statuses':entry['scenario_statuses']}),flush=True)
        if agg:data.append(agg)
        excluded.append((suggestion['M'],suggestion['D']))
    engine=torch.quasirandom.SobolEngine(2,scramble=True,seed=P['comparison']['sobol_seed']); sob=engine.draw(P['comparison']['budget_pairs']).numpy()
    for i in range(len(state['sobol']),P['comparison']['budget_pairs']):
        pt=LOWER+sob[i]*(UPPER-LOWER);entry={'iteration':i+1,'proposal':{'M':float(pt[0]),'D':float(pt[1])},'status':'RUNNING'};state['sobol'].append(entry);save(state_path,state);print(json.dumps({'method':'Sobol','iteration':i+1,'proposal':entry['proposal']}),flush=True)
        runs=evaluate_pair(*pt);agg=aggregate(runs);entry.update(status='COMPLETE' if agg else 'BLOCKED',scenario_cache_keys=[r['cache_key'] for r in runs],scenario_statuses=[r['status'] for r in runs],aggregate=agg);save(state_path,state);print(json.dumps({'method':'Sobol','iteration':i+1,'aggregate':agg,'statuses':entry['scenario_statuses']}),flush=True)
if __name__=='__main__':main()
