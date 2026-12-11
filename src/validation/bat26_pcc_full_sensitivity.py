"""Full-horizon independent LSODA sensitivity for S4, fixed gains."""
import json
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from scipy.integrate import solve_ivp
from validation.bat26_pcc_pilot import OUT as PILOT, PROTOCOL, Augmented
from validation.bat26_vsg_verification import measured_rows, write_json
from validation.bat26_pcc_final import OUT


def run(mode):
    s=PROTOCOL['scenarios'][3];init=json.loads((PILOT/f'S4_{mode}_initial.json').read_text());x=np.array(init['state']);m=Augmented(s,mode);m.base.load_profile=lambda t:3600.;speed=x[10]
    t=np.unique(np.r_[np.linspace(0,.06,2401),np.linspace(0,5.7,11401)])
    def event(t,y):return y[0]-201
    event.direction=-1;event.terminal=True
    sol=solve_ivp(lambda t,y:m.rotating(t,y,speed),(0,5.7),x,method='LSODA',rtol=2e-8,atol=2e-10,max_step=0.0002,t_eval=t,events=event)
    if not sol.success or len(sol.t)!=len(t) or sol.t[-1]!=5.7:
        write_json(OUT/f'S4_{mode}_sensitivity.json',dict(status='BLOCKED',horizon=float(sol.t[-1]),message=sol.message));return
    rows=[];controls=[]
    for ti,yi in zip(t,sol.y.T):
        m.controller.integrator=yi[15];rows.append(measured_rows(m.base,[ti],yi[:15,None])[0]);controls.append([m.controller.last_raw,m.controller.last_applied])
    rows=np.asarray(rows);controls=np.asarray(controls)
    with np.load(PILOT/f'S4_{mode}_trajectory.npz') as reference:
        assert np.array_equal(t,reference['time_s'])
        delta=np.max(abs(rows-reference['signals']),axis=0);dc=np.max(abs(controls-reference['controller'][:,:2]),axis=0)
    names=['vdc_V','frequency_Hz','vac_V','i_pack_A','i_bus_A','p_pcc_W','p_bus_W','p_pack_W','v_pack_V','soc','soh','dcdc','modulation','rocof_Hz_s','pref_eff_W','pv_W','dc_balance_W']
    write_json(OUT/f'S4_{mode}_sensitivity.json',dict(status='PASS',method='LSODA',rtol=2e-8,atol=2e-10,max_step_s=.0002,horizon_s=5.7,nfev=sol.nfev,max_abs_difference=dict(zip(names,delta)),request_applied_max_abs_V=dc.tolist(),signal_min=dict(zip(names,rows.min(axis=0))),signal_max=dict(zip(names,rows.max(axis=0)))))
    print(mode,'done nfev',sol.nfev,flush=True)

if __name__=='__main__':
    with ProcessPoolExecutor(2) as pool:list(pool.map(run,['feedforward','pi']))
