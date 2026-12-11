"""Independent high-accuracy first-cycle solver sensitivity for S4."""
import json
import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import minimize_scalar
from validation.bat26_pcc_pilot import OUT, PROTOCOL, Augmented
from validation.bat26_vsg_verification import write_json

def run(mode):
    s=PROTOCOL['scenarios'][3];m=Augmented(s,mode);m.base.load_profile=lambda t:3600.
    init=json.loads((OUT/f"S4_{mode}_initial.json").read_text());x=np.array(init['state']);w=x[10]
    load=m.base._load_at_time(0);r=load.l_h/(m.base.lcl.L2+load.l_h)
    def amplitude(y):return np.linalg.norm(r*y[4:7]+(load.r_ohm-r*(m.base.lcl.R2+load.r_ohm))*y[7:10],axis=0)/np.sqrt(3)
    results=[]
    for tol,dt in ((1e-8,50e-6),(1e-10,25e-6)):
        sol=solve_ivp(lambda t,y:m.rotating(t,y,w),(0,.03),x,method='DOP853',rtol=tol,atol=tol/100,max_step=dt,dense_output=True)
        if not sol.success or sol.t[-1]!=.03:raise RuntimeError(sol.message)
        t=np.linspace(0,.03,3001);v=amplitude(sol.sol(t));j=np.argmin(v)
        best=minimize_scalar(lambda t:amplitude(sol.sol(t)),bounds=(t[max(0,j-1)],t[min(j+1,len(t)-1)]),method='bounded',options={'xatol':1e-12})
        results.append(dict(rtol=tol,max_step_s=dt,min_V=float(best.fun),time_s=float(best.x),nfev=sol.nfev))
    step=json.loads((OUT/f'S4_{mode}_step.json').read_text())
    return dict(mode=mode,results=results,dense_vs_pilot_V=abs(results[-1]['min_V']-step['min_vac_V']))

if __name__=='__main__':
    result=[run(mode) for mode in ('feedforward','pi')]
    write_json(OUT/'early_refinement.json',result)
    print(json.dumps(result,indent=2))
