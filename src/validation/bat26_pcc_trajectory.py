"""Run fixed-gain 5.7-second pilot trajectories with dense early diagnostics."""
import json
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import minimize_scalar
from validation.bat26_pcc_pilot import OUT, PROTOCOL, Augmented
from validation.bat26_vsg_verification import measured_rows, bounds_margins, recovery_time, write_json


def run(job):
    mode,s=job
    path=OUT/f"{s['id']}_{mode}_initial.json"
    init=json.loads(path.read_text())
    if not init['success']:
        write_json(OUT/f"{s['id']}_{mode}_step.json",dict(status='BLOCKED_INITIAL'));return
    m=Augmented(s,mode);x=np.array(init['state'])
    m.controller.integrator=float(x[15])
    pre=measured_rows(m.base,[0.],x[:15,None])[0]
    m.base.load_profile=lambda t:3600.
    speed=x[10]
    def rhs(t,y):return m.rotating(t,y,speed)
    f=rhs(0,x);jac=np.empty((16,16))
    for j in range(16):
        y=x.copy();h=1e-7*max(1,abs(x[j]));y[j]+=h;jac[:,j]=(rhs(0,y)-f)/h
    def event(t,y):return y[0]-201.
    event.terminal=True;event.direction=-1
    sol=solve_ivp(rhs,(0,5.7),x,method='Radau',rtol=1e-7,atol=1e-9,jac=jac,max_step=.005,dense_output=True,events=event)
    if not sol.success or abs(sol.t[-1]-5.7)>1e-10:
        write_json(OUT/f"{s['id']}_{mode}_step.json",dict(status='BLOCKED_HORIZON',message=sol.message,time_s=float(sol.t[-1])));return
    t=np.unique(np.r_[np.linspace(0,.06,2401),np.linspace(0,5.7,11401)])
    y=sol.sol(t);rows=[];ctrl=[]
    for ti,yi in zip(t,y.T):
        m.controller.integrator=float(yi[15])
        rows.append(measured_rows(m.base,[ti],yi[:15,None])[0])
        ctrl.append((m.controller.last_raw,m.controller.last_applied, m.controller.integrator_derivative))
    rows=np.array(rows);ctrl=np.array(ctrl)
    # PCC voltage depends only on filter capacitor and current states at fixed load.
    load=m.base._load_at_time(0);ratio=load.l_h/(m.base.lcl.L2+load.l_h)
    def vac(ti):
        z=sol.sol(ti);v=ratio*z[4:7]+(load.r_ohm-ratio*(m.base.lcl.R2+load.r_ohm))*z[7:10]
        return np.linalg.norm(v,axis=0)/np.sqrt(3)
    grid=np.linspace(0,5.7,114001);v=vac(grid);j=int(np.argmin(v));tm=grid[j]
    if 0<j<len(grid)-1:tm=minimize_scalar(vac,bounds=(grid[j-1],grid[j+1]),method='bounded',options={'xatol':1e-12}).x
    vmin=float(vac(tm));bounds=PROTOCOL['bounds'];margins=bounds_margins(rows);margins['vac_low_V']=vmin-bounds['vac_min_V']
    freq=rows[:,1];rec=recovery_time(t,freq)
    margins['frequency_drop_Hz']=bounds['frequency_drop_Hz']-max(0,pre[1]-min(freq))
    margins['vdc_excursion_V']=.05*pre[0]-max(abs(rows[:,0]-pre[0]))
    margins['recovery_s']=None if rec is None else 5-rec
    fails=[k for k,value in margins.items() if value is None or value<0]
    if max(rows[:,11])>.5:fails.append('dcdc_saturated')
    saturation=ctrl[:,0]>ctrl[:,1]+1e-8
    tail=t>=5.6
    np.savez_compressed(OUT/f"{s['id']}_{mode}_trajectory.npz",time_s=t,rotating_states=y.T,signals=rows,controller=ctrl)
    info=dict(status='FAIL' if fails else 'PASS',failed=fails,margins=margins,horizon_s=5.7,root=init,
              min_vac_V=vmin,min_vac_time_s=float(tm),max_vac_V=float(max(v)),min_frequency_Hz=float(min(freq)),max_rocof_Hz_s=float(max(abs(rows[:,13]))),
              pcc_final_W=float(np.trapezoid(rows[tail,5],t[tail])/(t[-1]-t[tail][0])),pref_eff_final_W=float(np.trapezoid(rows[tail,14],t[tail])/(t[-1]-t[tail][0])),
              modulation_fraction=float(np.mean(saturation)),modulation_max=float(max(rows[:,12])),dcdc_fraction=float(np.mean(rows[:,11]>.5)),
              i2_phase_peak_A=float(max(abs(y[7:10].ravel()))),nfev=sol.nfev)
    write_json(OUT/f"{s['id']}_{mode}_step.json",info)
    print(s['id'],mode,info['status'],fails,'vac',vmin,flush=True)

if __name__=='__main__':
    jobs=[(mode,s) for mode in ('feedforward','pi') for s in PROTOCOL['scenarios'][:4]]
    with ProcessPoolExecutor(2) as pool:list(pool.map(run,jobs))
