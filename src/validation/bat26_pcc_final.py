"""Frozen-gain independent and regression scenarios for optional PCC control."""
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import minimize_scalar
from validation.bat26_pcc_pilot import Augmented, initialize
from validation.bat26_pcc_design import analyze
from validation.bat26_vsg_verification import PROTOCOL as PRIOR, OUT as OLD, measured_rows, bounds_margins, recovery_time, physical_states, write_json

OUT=OLD.parent/'bat26_vsg_pcc_final'
PROTOCOL=json.loads((OUT/'protocol.json').read_text())
SCENARIOS=[*PRIOR['scenarios'][4:],*PROTOCOL['scenarios']]


def check_orbit(m,x,record):
    if not record['success']:return {'status':'BLOCKED','reason':'periodic root or integration'}
    m.controller.integrator=x[15]
    a=measured_rows(m.base,[0.],x[:15,None])
    margins=bounds_margins(a)
    fail=[k for k,v in margins.items() if v < -1e-8]
    if a[0,11]>.5:fail.append('dcdc_saturated')
    m.rhs(0,x,True)
    raw,applied=m.controller.last_raw,m.controller.last_applied
    return dict(status='FAIL' if fail else 'PASS',failed=fail,margins=margins,requested_V=raw,applied_V=applied,modulation_limited=bool(raw>applied+1e-8),period_s=record['period_s'],closure=record['closure'],root_residual=record['root_residual'])


def simulate(job):
    mode,s=job;case=s['id'];tag=f'{case}_{mode}';path=OUT/(tag+'.json')
    try:
        seed=json.loads((OLD/'S1'/'sobol'/'verification.json').read_text())['pre']['state']
        m,x,orbit=initialize(s,mode,seed_state=seed)
        pre=check_orbit(m,x,orbit)
        result=dict(scenario=s,mode=mode,initial=pre,initial_orbit=orbit)
        if pre['status']!='PASS':
            result['status']='BLOCKED' if pre['status']=='BLOCKED' else 'FAIL';write_json(path,result);return
        phase=np.deg2rad(s.get('phase_deg',0.))
        x=physical_states(x,1.,phase)
        m.controller.integrator=x[15]
        pre_signal=measured_rows(m.base,[0.],x[:15,None])[0]
        m.base.load_profile=lambda t:s['load_post_W']
        speed=x[10]
        def rhs(t,y):return m.rotating(t,y,speed)
        f=rhs(0,x);jac=np.empty((16,16))
        for j in range(16):
            y=x.copy();h=1e-7*max(1.,abs(x[j]));y[j]+=h;jac[:,j]=(rhs(0,y)-f)/h
        def event(t,y):return y[0]-201.
        event.terminal=True;event.direction=-1
        sol=solve_ivp(rhs,(0,5.7),x,method='Radau',rtol=1e-7,atol=1e-9,jac=jac,max_step=.005,dense_output=True,events=event)
        if not sol.success or abs(sol.t[-1]-5.7)>1e-10:
            result.update(status='BLOCKED',reason='horizon',horizon=float(sol.t[-1]),message=sol.message,event201=sol.t_events[0].tolist());write_json(path,result);return
        t=np.unique(np.r_[np.linspace(0,.06,2401),np.linspace(0,5.7,11401)])
        y=sol.sol(t);rows=[];controls=[]
        for ti,yi in zip(t,y.T):
            m.controller.integrator=float(yi[15]);rows.append(measured_rows(m.base,[ti],yi[:15,None])[0]);controls.append([m.controller.last_raw,m.controller.last_applied,m.controller.integrator_derivative])
        rows=np.asarray(rows);controls=np.asarray(controls)
        load=m.base._load_at_time(0.);ratio=load.l_h/(m.base.lcl.L2+load.l_h)
        def vac(time):
            z=sol.sol(time);v=ratio*z[4:7]+(load.r_ohm-ratio*(m.base.lcl.R2+load.r_ohm))*z[7:10]
            return np.linalg.norm(v,axis=0)/np.sqrt(3)
        grid=np.linspace(0,5.7,114001);vv=vac(grid);j=int(np.argmin(vv));tm=grid[j]
        if 0<j<len(grid)-1:tm=minimize_scalar(vac,bounds=(grid[j-1],grid[j+1]),method='bounded',options={'xatol':1e-12}).x
        low=float(vac(tm));margins=bounds_margins(rows);margins['vac_low_V']=low-104.5;margins['vac_high_V']=115.5-float(max(vv))
        margins['frequency_drop_Hz']=.5-max(0.,pre_signal[1]-min(rows[:,1]))
        margins['vdc_excursion_V']=.05*pre_signal[0]-max(abs(rows[:,0]-pre_signal[0]))
        recovery=recovery_time(t,rows[:,1]);margins['recovery_s']=None if recovery is None else 5-recovery
        fails=[k for k,v in margins.items() if v is None or v < -1e-8]
        if np.any(rows[:,11]>.5):fails.append('dcdc_saturated')
        physical=physical_states(y,t,speed)
        final=y[:,-1];seed=physical_states(final,1.,-final[11]);postscenario=dict(s,soc=float(final[12]))
        pm,px,porbit=initialize(postscenario,mode,load_W=s['load_post_W'],throughput=float(final[14]),seed_state=seed)
        post=check_orbit(pm,px,porbit)
        if post['status']=='PASS':
            modal=analyze(postscenario,mode,porbit,load_W=s['load_post_W'])
        else:modal={'status':'BLOCKED','reason':'post orbit not admissible'}
        premodal=analyze(s,mode,orbit)
        capacity=.95*y[0]/(2*np.sqrt(2));request=controls[:,0];applied=controls[:,1]
        tail=t>=5.6
        np.savez_compressed(OUT/(tag+'.npz'),time_s=t,rotating_states=y.T,signals=rows,controller=controls)
        status='FAIL' if fails or post['status']=='FAIL' else ('BLOCKED' if post['status']=='BLOCKED' else ('REVIEW' if modal['status']!='PASS' or premodal['status']!='PASS' else 'PASS'))
        result.update(status=status,failed=fails,margins=margins,post=post,post_orbit=porbit,pre_floquet=premodal,post_floquet=modal,horizon_s=float(sol.t[-1]),nfev=sol.nfev,
                      vac_min_V=low,vac_min_time_s=float(tm),vac_max_V=float(max(vv)),frequency_min_Hz=float(min(rows[:,1])),rocof_max_Hz_s=float(max(abs(rows[:,13]))),
                      pcc_final_W=float(np.trapezoid(rows[tail,5],t[tail])/(t[-1]-t[tail][0])),pref_final_W=float(np.trapezoid(rows[tail,14],t[tail])/(t[-1]-t[tail][0])),
                      bridge_headroom_min_V=float(min(capacity-request)),modulation_at_limit_fraction=float(np.mean(rows[:,12]>=.95-1e-7)),
                      request_exceeds_capacity_fraction=float(np.mean(request>capacity+1e-8)),dcdc_saturated_fraction=float(np.mean(rows[:,11]>.5)),
                      ac_phase_peak_A=float(max(abs(physical[7:10].ravel()))))
        write_json(path,result)
        print(tag,status,'vac',round(low,4),'mod clip',result['request_exceeds_capacity_fraction'],'post',post['status'],flush=True)
    except Exception as e:
        write_json(path,dict(scenario=s,mode=mode,status='BLOCKED',reason=repr(e)))
        print(tag,'BLOCKED',repr(e),flush=True)

if __name__=='__main__':
    with ProcessPoolExecutor(2) as pool:list(pool.map(simulate,[(mode,s) for s in SCENARIOS for mode in ('feedforward','pi')]))
