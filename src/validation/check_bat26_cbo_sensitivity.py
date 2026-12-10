"""Full-horizon solver refinement at best observed new candidates and baseline."""
import json,sys,concurrent.futures
from pathlib import Path
import numpy as np
SRC=Path(__file__).resolve().parents[1];sys.path.insert(0,str(SRC))
from validation import bat26_vsg_cbo as c

def main():
 state=json.loads((c.OUT/'campaign.json').read_text());jobs=[]
 base=next(z for z in state['initial'] if z['M']==120 and z['D']==2000);idx=int(np.argmax(base['scenario_objectives']));s=c.IDS[idx]
 jobs.append({'label':'historical_reference','M':120.,'D':2000.,'scenario':s,'base_npz':str(c.HIST/f'{s}_M120_D2000.npz')})
 for method in ('cbo','sobol'):
  eligible=[x for x in state[method] if x.get('aggregate') and x['aggregate']['feasible']]
  if not eligible:continue
  best=min(eligible,key=lambda x:x['aggregate']['objective']);idx=int(np.argmax(best['aggregate']['scenario_objectives']));s=c.IDS[idx]
  jobs.append({'label':f'{method}_best_new','M':best['proposal']['M'],'D':best['proposal']['D'],'scenario':s,'base_npz':str(c.OUT/'evaluations'/(best['scenario_cache_keys'][idx]+'.npz'))})
 print(json.dumps({'jobs':jobs}),flush=True)
 with concurrent.futures.ProcessPoolExecutor(max_workers=2) as ex:results=list(ex.map(c._case_args,[(j['M'],j['D'],j['scenario'],True) for j in jobs]))
 all_out=[]
 for j,r in zip(jobs,results):
  rec={**j,'refined_status':r['status'],'horizon_complete':r.get('horizon_complete',False),'cache_key':r['cache_key']}
  if r.get('horizon_complete') and Path(j['base_npz']).exists():
   base=np.load(j['base_npz'])['signals'];new=np.load(c.OUT/'evaluations'/(r['cache_key']+'.npz'))['signals'];assert base.shape==new.shape and np.array_equal(base[:,0],new[:,0])
   delta={'vdc_max_abs_V':float(max(abs(base[:,1]-new[:,1]))),'frequency_max_abs_Hz':float(max(abs(base[:,2]-new[:,2]))),'vac_max_abs_V':float(max(abs(base[:,3]-new[:,3]))),'rocof_max_abs_Hz_s':float(max(abs(base[:,14]-new[:,14]))),'pack_current_max_abs_A':float(max(abs(base[:,4]-new[:,4])))}
   tol={'vdc_max_abs_V':.1,'frequency_max_abs_Hz':.001,'vac_max_abs_V':.1,'rocof_max_abs_Hz_s':.02,'pack_current_max_abs_A':.05};rec.update(delta=delta,tolerances=tol,status='PASS' if all(delta[k]<=tol[k] for k in tol) else 'REVIEW')
  else:rec['status']='BLOCKED'
  all_out.append(rec)
 (c.OUT/'full_horizon_sensitivity.json').write_text(json.dumps(all_out,indent=2)+'\n');print(json.dumps(all_out,indent=2))
if __name__=='__main__':main()
