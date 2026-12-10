"""Independent short-horizon RK45 comparison for a completed candidate."""
import argparse,json,sys,time
from pathlib import Path
import numpy as np
from scipy.integrate import solve_ivp
SRC=Path(__file__).resolve().parents[1];sys.path.insert(0,str(SRC))
from validation import run_bat26_vsg_optimization as o

def main():
 p=argparse.ArgumentParser();p.add_argument('--scenario',default='S1');p.add_argument('--M',type=float,default=120);p.add_argument('--D',type=float,default=2000);a=p.parse_args()
 c=json.loads(o.DESIGN.read_text());s=next(z for z in c['scenarios'] if z['id']==a.scenario);m=o.model_for(s,a.M,a.D);x,fit,res=o.initial(m,s)
 if not fit.success or res>1e-7:raise RuntimeError('Initialization did not close')
 m.load_profile=lambda t:3600.;t=np.linspace(0,1.5,3001);start=time.time()
 sol=solve_ivp(m.system_dynamics,(0,1.5),x,method='RK45',rtol=2e-7,atol=2e-10,max_step=5e-5,t_eval=t)
 if not sol.success or len(sol.t)!=len(t):raise RuntimeError(sol.message)
 arr=np.vstack([o.signals(m,t,sol.y[:,i]) for i,t in enumerate(sol.t)])
 tag=f'{a.scenario}_M{a.M:g}_D{a.D:g}';ref=np.load(o.OUT/'cases'/f'{tag}.npz')['signals'][:len(t)]
 diffs={'vdc_max_abs_V':float(max(abs(arr[:,0]-ref[:,1]))),'frequency_max_abs_Hz':float(max(abs(arr[:,1]-ref[:,2]))),'vac_max_abs_V':float(max(abs(arr[:,2]-ref[:,3]))),'rocof_max_abs_Hz_s':float(max(abs(arr[:,13]-ref[:,14]))),'pack_current_max_abs_A':float(max(abs(arr[:,3]-ref[:,4])))}
 limits={'vdc_max_abs_V':.1,'frequency_max_abs_Hz':.001,'vac_max_abs_V':.1,'rocof_max_abs_Hz_s':.02,'pack_current_max_abs_A':.05}
 data={'case':tag,'duration_s':1.5,'comparison':'LSODA vs independent RK45 rtol=2e-7 atol=2e-10 max_step=5e-5','diffs':diffs,'limits':limits,'status':'PASS' if all(diffs[k]<=limits[k] for k in diffs) else 'REVIEW','nfev':sol.nfev,'elapsed_s':time.time()-start}
 (o.OUT/'solver_extended_comparison.json').write_text(json.dumps(data,indent=2)+'\n');print(json.dumps(data),flush=True)
if __name__=='__main__':main()
