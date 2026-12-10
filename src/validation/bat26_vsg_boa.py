"""Constrained Arora-Singh BOA in normalized coordinates; cached plant runs."""
from __future__ import annotations
import argparse,concurrent.futures,hashlib,json,os,platform,sys,time
from pathlib import Path
import numpy as np
SRC=Path(__file__).resolve().parents[1];ROOT=SRC.parent;sys.path.insert(0,str(SRC))
from validation import bat26_vsg_cbo as cbo
OUT=ROOT/'outputs/analysis/bat26_vsg_boa';P=json.loads((OUT/'protocol.json').read_text())
LOW=np.array([2.,200.]);HIGH=np.array([160.,2500.])

def normalize(x):return (np.asarray(x,dtype=float)-LOW)/(HIGH-LOW)
def denormalize(x):return LOW+np.asarray(x,dtype=float)*(HIGH-LOW)
def fragrance(j,c,a):
    if j is None or not np.isfinite(j) or j<0:raise ValueError('non-negative observed objective required')
    return c*(1/(1+j))**a

def global_move(x,best,r,f):return x+f*(r*r*best-x)
def local_move(x,xj,xk,r,f):return x+f*(r*r*xj-xk)

def select_parent(parent,child):
    # An unknown numerical outcome never acquires a made-up objective or replaces a feasible parent.
    if not child.get('feasible',False) or child.get('objective') is None:return parent
    if not parent.get('feasible',False) or parent.get('objective') is None:return child
    return child if child['objective']<parent['objective'] else parent

def farthest_initial(history):
    candidates=sorted(history,key=lambda r:(r['M'],r['D']));xy=np.array([normalize([r['M'],r['D']]) for r in candidates]);chosen=[0]
    while len(chosen)<4:
        dist=[min(np.linalg.norm(x-xy[j]) for j in chosen) if i not in chosen else -1 for i,x in enumerate(xy)];chosen.append(int(np.argmax(dist)))
    return [candidates[i] for i in chosen]

def plan_generation(population,rng,iteration):
    a=P['a_schedule'][iteration];best=min((r for r in population if r['feasible']),key=lambda r:r['objective']);g=normalize([best['M'],best['D']]);x=np.array([normalize([r['M'],r['D']]) for r in population]);plan=[]
    for i,row in enumerate(population):
        sw=float(rng.random());r=float(rng.random());f=fragrance(row['objective'],P['c'],a);peers=None
        if sw<P['p_global']:mode='global';raw=global_move(x[i],g,r,f)
        else:
            mode='local';peers=rng.choice([j for j in range(len(x)) if j!=i],2,replace=False).tolist();raw=local_move(x[i],x[peers[0]],x[peers[1]],r,f)
        y=np.clip(raw,0,1);md=denormalize(y)
        plan.append({'particle':i,'mode':mode,'switch_draw':sw,'movement_r':r,'fragrance':f,'a':a,'peers':peers,'normalized_parent':x[i].tolist(),'normalized_raw':raw.tolist(),'normalized_proposed':y.tolist(),'clipped':bool(np.any(y!=raw)),'M':float(md[0]),'D':float(md[1])})
    return plan

def cache_key(m,d,scenario):
    s=next(x for x in cbo.CONF['scenarios'] if x['id']==scenario);man=cbo.provenance();data={'fingerprint':man['fingerprint'],'scenario':s,'M':m,'D':d,'solver':cbo.CONF['solver']}
    return hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()

def expected_cache(m,d):
    # Exact equality only: no near-match substitutions or unverified result reuse.
    hist=next((r for r in cbo.history() if r['M']==m and r['D']==d),None)
    if hist is not None:
        return {s:{'key':str((cbo.HIST/f'{s}_M{m:g}_D{d:g}.json').relative_to(ROOT)),'existed_before_request':True,'kind':'historical_audited'} for s in cbo.IDS}
    keys={s:cache_key(m,d,s) for s in cbo.IDS};return {s:{'key':k,'existed_before_request':(cbo.OUT/'evaluations'/(k+'.json')).exists(),'kind':'shared_cache'} for s,k in keys.items()}

def audit_history():
    audit=json.loads((cbo.OUT/'historical_audit.json').read_text());assert audit['status']=='PASS' and audit['num_complete_pairs']==9
    for name,digest in audit['records'].items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=digest:raise RuntimeError('Historical file hash mismatch: '+name)
    old=json.loads((cbo.OUT/'model_manifest.json').read_text());now=cbo.provenance()
    if old['fingerprint']!=now['fingerprint']:raise RuntimeError('Model cache fingerprint differs from audited CBO runtime')
    return now

def save(path,data):
    t=path.with_suffix('.tmp');t.write_text(json.dumps(data,indent=2)+'\n');os.replace(t,path)

def run_pair(p):
    pre=p['cache_before']; start=time.time()
    if all(q['kind']=='historical_audited' for q in pre.values()):
        runs=[json.loads((ROOT/pre[s]['key']).read_text()) for s in cbo.IDS]
    else:
        with concurrent.futures.ProcessPoolExecutor(max_workers=2) as ex:
            runs=list(ex.map(cbo._case_args,[(p['M'],p['D'],s,False) for s in cbo.IDS]))
        for s,r in zip(cbo.IDS,runs):
            if pre[s]['key']!=r['cache_key']:raise RuntimeError('Cache key mismatch')
    agg=cbo.aggregate(runs)
    if agg is None:result={'M':p['M'],'D':p['D'],'objective':None,'feasible':False,'status':'BLOCKED','statuses':[r['status'] for r in runs]}
    else:result={**agg,'status':'FEASIBLE' if agg['feasible'] else 'INFEASIBLE'}
    return {'proposal':p,'aggregate':result,'cache':pre,'wall_s':time.time()-start,'scenario_elapsed_s':[r.get('elapsed_s') for r in runs]}

def diversity(pop):
    x=np.array([normalize([r['M'],r['D']]) for r in pop]);return float(np.mean([np.linalg.norm(x[i]-x[j]) for i in range(len(x)) for j in range(i)]))

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--campaign',action='store_true');a=ap.parse_args();man=audit_history();history=cbo.history();initial=farthest_initial(history);path=OUT/'campaign.json';algorithm_hash=hashlib.sha256(Path(__file__).read_bytes()+(OUT/'protocol.json').read_bytes()).hexdigest()
    if path.exists():state=json.loads(path.read_text())
    else:
        rng=np.random.default_rng(P['seed']);state={'algorithm_hash':algorithm_hash,'model_fingerprint':man['fingerprint'],'initial_population':initial,'initial_history_count':9,'initial_population_scenario_cache_reused':16,'population':initial,'rng_state':rng.bit_generator.state,'generations':[],'current':None,'new_pairs_cap':P['new_pair_cap'],'new_scenario_simulations_cap':P['new_scenario_simulation_cap']};save(path,state)
    if state['algorithm_hash']!=algorithm_hash or state['model_fingerprint']!=man['fingerprint']:raise RuntimeError('Algorithm or physical model changed; refuse stale state')
    if not a.campaign:print(json.dumps({'initial_population':initial,'model_fingerprint':man['fingerprint']},indent=2));return
    while len(state['generations'])<P['iterations']:
        generation=len(state['generations'])
        if state['current'] is None:
            rng=np.random.default_rng();rng.bit_generator.state=state['rng_state'];plan=plan_generation(state['population'],rng,generation);
            for item in plan:item['cache_before']=expected_cache(item['M'],item['D'])
            state['current']={'iteration':generation+1,'plan':plan,'results':[],'diversity_before':diversity(state['population'])};state['rng_state']=rng.bit_generator.state;save(path,state)
        current=state['current']
        while len(current['results'])<len(current['plan']):
            i=len(current['results']);p=current['plan'][i];print(json.dumps({'iteration':generation+1,'particle':i,'proposal':p}),flush=True)
            result=run_pair(p);current['results'].append(result);save(path,state);print(json.dumps({'iteration':generation+1,'particle':i,'aggregate':result['aggregate'],'wall_s':result['wall_s'],'cache':result['cache']}),flush=True)
        previous=state['population'];state['population']=[select_parent(previous[i],current['results'][i]['aggregate']) for i in range(4)];current['diversity_after']=diversity(state['population']);current['best_after']=min(r['objective'] for r in state['population'] if r['feasible']);state['generations'].append(current);state['current']=None;save(path,state)
    print(json.dumps({'event':'completed','best':min((r for r in state['population'] if r['feasible']),key=lambda r:r['objective'])}),flush=True)
if __name__=='__main__':main()
