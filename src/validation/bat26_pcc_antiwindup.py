"""Forced-saturation bench: ideal fixed PCC and externally varied DC supply."""
import json
import numpy as np
from scipy.integrate import solve_ivp
from validation.bat26_pcc_pilot import Augmented, PROTOCOL
from validation.bat26_vsg_verification import write_json
from validation.bat26_pcc_final import OUT


def run(kaw):
    s=PROTOCOL['scenarios'][0];m=Augmented(s,'pi');m.controller.kaw=kaw
    seed=json.loads((OUT.parent/'bat26_vsg_pcc_control/S1_pi_initial.json').read_text());x=np.array(seed['state']);x[15]=8.
    values=[]
    for start,end,vdc in ((0.,.4,300.),(.4,1.4,350.)):
        x[0]=vdc
        if start > 0:
            x[4:10] *= 100./110.
        def rhs(t,z):
            y=x.copy();y[15]=z[0];m.rhs(t,y);return [m.controller.integrator_derivative]
        t=np.linspace(start,end,401)
        sol=solve_ivp(rhs,(start,end),[x[15]],t_eval=t,rtol=1e-9,atol=1e-11,max_step=.002)
        if not sol.success or sol.t[-1]!=end:raise RuntimeError(sol.message)
        for ti,z in zip(sol.t,sol.y[0]):
            y=x.copy();y[15]=z;m.rhs(ti,y)
            values.append([ti,vdc,z,m.controller.last_raw,m.controller.last_applied,m.controller.integrator_derivative])
        x[15]=sol.y[0,-1]
    return np.array(values)

if __name__=='__main__':
    anti=run(20.);none=run(0.)
    np.savetxt(OUT/'antiwindup.csv',np.column_stack((anti,none[:,2:])),delimiter=',',comments='',header='time_s,vdc_forced_V,xi_with,raw_with,applied_with,dxi_with,xi_without,raw_without,applied_without,dxi_without')
    info={'description':'Directed controller bench with frozen AC states and externally imposed Vdc; physical plant trajectory is not simulated.', 'initial_xi_V':float(anti[0,2]),'xi_before_release_V':float(anti[400,2]),'xi_final_V':float(anti[-1,2]),'raw_gap_before_release_V':float(anti[400,3]-anti[400,4]),'raw_gap_after_release_V':float(anti[401,3]-anti[401,4]),'without_antiwindup_xi_before_release_V':float(none[400,2]),'saturated_initial':bool(anti[0,3]>anti[0,4]),'unsaturated_after_release':bool(abs(anti[401,3]-anti[401,4])<1e-9)}
    assert info['saturated_initial'] and info['unsaturated_after_release'] and info['xi_before_release_V']<info['initial_xi_V'] and info['xi_final_V']>info['xi_before_release_V']
    write_json(OUT/'antiwindup.json',info);print(json.dumps(info,indent=2))
