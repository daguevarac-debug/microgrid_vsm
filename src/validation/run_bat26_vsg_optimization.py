"""Persistent constrained VSG candidate evaluator; design hypotheses in design.json."""
from __future__ import annotations
import argparse,hashlib,json,os,platform,sys,time
from pathlib import Path
import numpy as np
import scipy
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares
SRC=Path(__file__).resolve().parents[1]; ROOT=SRC.parent;sys.path.insert(0,str(SRC))
from validation.run_bat26_vsg_periodic import J, IDX, S, DERS, frozen_rhs
from validation.validate_objective2_small_signal_stability import periodic_residual,build_state_scales
from bess.leaf_48module_pack import Leaf48ModulePack
from validation.validate_bat26_55_n1_profile import build_battery,fixture_parameters
from controllers.gfm_controller import GFMController
from microgrid import MicrogridWithBESS
from pv_model import build_longi_500m_datasheet_consistent_array
OUT=ROOT/'outputs/analysis/bat26_vsg_optimization'; DESIGN=OUT/'design.json'

def model_for(s,m,d):
    pack=Leaf48ModulePack(q_init_case_ah=s['qeff_Ah'])
    model=MicrogridWithBESS(controller=GFMController(p_ref=4000,inertia_m=m,damping_d=d),bess_model=build_battery(s['qeff_Ah']),leaf_pack=pack,dcdc_parameters=fixture_parameters(pack),capacity_snapshot=pack.capacity(),aging_mode='blast',blast_profile_kind='synthetic',irradiance_profile=lambda t:s['irradiance_W_m2'],temperature_profile=lambda t:s['temperature_C'],load_profile=lambda t:3000.)
    model.pv=build_longi_500m_datasheet_consistent_array();model.plant.pv=model.pv
    return model

def initial(m,s):
    def unpack(z):
        x=np.zeros(15);x[IDX]=z*S;x[11]=0.;x[12]=s['soc'];x[14]=0.;return x
    def fun(z):
        x=unpack(z);dx=np.array(m.system_dynamics(0.,x))
        for b in (1,4,7):dx[b:b+3]-=x[10]*(J@x[b:b+3])
        return dx[IDX]/DERS
    z=np.array(m.initial_state_with_bess())[IDX]/S
    lo=np.r_[205/340,np.repeat(-5.,3),np.repeat(-3.,3),np.repeat(-5.,3),350/377,-3.]
    hi=np.r_[450/340,np.repeat(5.,3),np.repeat(3.,3),np.repeat(5.,3),410/377,3.]
    fit=least_squares(fun,z,bounds=(lo,hi),xtol=1e-12,ftol=1e-12,gtol=1e-12,max_nfev=1000)
    x=unpack(fit.x); return x,fit,float(np.max(np.abs(fun(fit.x))))

def signals(m,t,x):
    b=m.integrated_signals(float(t),x)
    _,load,c=m._compute_step_control(float(t),x[0],x[1:4],x[7:10],x[10],x[11],vc=x[4:7],soc_bess=b['soc_bess'],soh_bess=b['soh_bess'],i_bess_max_available=b['i_bess_max_available'],p_bess_dc_max_available=b['p_bess_dc_max_available'],p_bess_dc_actual=b['p_bus'])
    *_,v=m.plant.lcl_derivatives_with_rl_load(c.v_inv,x[1:4],x[4:7],x[7:10],load)
    dx=np.asarray(m.system_dynamics(float(t),x));ipv=m.plant.pv_current(x[0],m.irradiance_profile(t),m.temperature_profile(t));ppv=x[0]*ipv
    return np.array([x[0],x[10]/(2*np.pi),np.linalg.norm(v)/np.sqrt(3),b['i_pack'],b['i_bus'],b['p_pcc'],b['p_bus'],b['p_pack'],b['v_pack'],b['soc_bess'],b['soh_bess'],b['dcdc_saturated'],c.m_ctrl,dx[10]/(2*np.pi),c.p_cmd,ppv,ppv+b['p_bus']-x[0]*c.idc_inv-x[0]*m.dcp.Cdc*dx[0]])

def run(s,mval,dval,conf,init_only=False):
    t0=time.time();m=model_for(s,mval,dval);x,fit,res=initial(m,s);period=2*np.pi/x[10];ts=np.linspace(0,period,101)
    data={'scenario':s,'M':mval,'D':dval,'root_success':bool(fit.success),'root_message':fit.message,'root_nfev':fit.nfev,'root_residual':res,'state_phase0':x.tolist()}
    if not fit.success or res>1e-7:
        data.update(status='BLOCKED_ROOT',elapsed_s=time.time()-t0);return data,None
    orbit=solve_ivp(frozen_rhs(m),(0,period),x,method='RK45',rtol=1e-6,atol=1e-9,max_step=1e-4,t_eval=ts)
    if not orbit.success or orbit.y.shape[1]!=len(ts):
        data.update(status='BLOCKED_ORBIT',elapsed_s=time.time()-t0);return data,None
    per=periodic_residual(x[:12],orbit.y[:12,-1],build_state_scales(12));rc=abs(orbit.y[13,-1]-x[13]);pre=np.array([signals(m,t,orbit.y[:,i]) for i,t in enumerate(ts)])
    b=conf['bounds'];av=lambda a:float(np.trapezoid(a,ts)/period)
    pre_v=av(pre[:,0]); pre_p=av(pre[:,7]);pre_f=av(pre[:,1]);
    initial_checks={'periodic':bool(per['periodic_enough'] and rc<1e-5),'vdc':bool(np.min(pre[:,0])>=b['vdc_min_V'] and np.max(pre[:,0])<=b['vdc_max_V']),'vac':bool(np.min(pre[:,2])>=b['vac_min_V'] and np.max(pre[:,2])<=b['vac_max_V']),'voltage_pack':bool(np.min(pre[:,8])>=b['pack_voltage_min_V'] and np.max(pre[:,8])<=b['pack_voltage_max_V']),'current_pack':bool(np.max(abs(pre[:,3]))<=b['pack_current_abs_A']+1e-7),'current_bus':bool(np.max(abs(pre[:,4]))<=b['bus_current_abs_A']+1e-7),'power_bus':bool(np.max(abs(pre[:,6]))<=b['bus_power_abs_W']+1e-6),'soc':bool(np.min(pre[:,9])>=b['soc_min'] and np.max(pre[:,9])<=b['soc_max']),'soh':bool(np.min(pre[:,10])>=b['soh_min']),'modulation':bool(np.max(pre[:,12])<=b['modulation_max']+1e-9),'no_converter_saturation':bool(np.max(pre[:,11])<.5),'finite':bool(np.isfinite(pre).all())}
    data.update(period_s=period,periodic_residual=per,rc_residual_V=rc,initial_checks=initial_checks,pre_vdc_V=pre_v,pre_frequency_Hz=pre_f,pre_pack_power_W=pre_p,pre_pcc_W=av(pre[:,5]),pre_pv_W=av(pre[:,15]),pre_bus_power_W=av(pre[:,6]),pre_ref_eff_W=av(pre[:,14]),pre_vpack_V=av(pre[:,8]),pre_ac_V=av(pre[:,2]),pre_dc_balance_max_W=float(max(abs(pre[:,16]))))
    if not all(initial_checks.values()):
        data.update(status='INFEASIBLE_INITIAL',elapsed_s=time.time()-t0);return data,None
    if init_only:
        data.update(status='INITIAL_PASS',elapsed_s=time.time()-t0);return data,None
    m.load_profile=lambda t:3600.
    H=conf['horizon_s']; dt=conf['sample_step_s'];t=np.linspace(0,H,round(H/dt)+1)
    def event(t,x):return x[0]-201
    event.terminal=True;event.direction=-1
    st=conf['solver']; sol=solve_ivp(m.system_dynamics,(0,H),x,method=st['method'],rtol=st['rtol'],atol=st['atol'],max_step=st['max_step_s'],t_eval=t,events=event)
    reached=bool(sol.success and len(sol.t)==len(t) and abs(sol.t[-1]-H)<1e-10 and not len(sol.t_events[0]));data.update(solver_success=bool(sol.success),solver_message=sol.message,solver_nfev=sol.nfev,horizon_reached_s=float(sol.t[-1]),horizon_complete=reached,pre_uvlo_201_event=bool(len(sol.t_events[0])))
    if not reached:
        data.update(status='BLOCKED_HORIZON',elapsed_s=time.time()-t0);return data,None
    arr=np.vstack([signals(m,t,sol.y[:,i]) for i,t in enumerate(sol.t)])
    freq=arr[:,1];inside=abs(freq-60)<=b['frequency_band_Hz']; dwell=round(b['recovery_dwell_s']/dt);recovery=None
    # First uninterrupted interval beginning no later than 5 s; no need for a prior excursion.
    invalid=np.r_[0,np.cumsum(~inside)]
    for i in range(len(t)-dwell):
        if t[i]>b['recovery_max_s']:break
        if invalid[i+dwell+1]-invalid[i]==0:recovery=float(t[i]);break
    imin=round(1.5/dt);energy=float(np.trapezoid(abs(arr[:imin+1,7]),t[:imin+1])/3600);incremental=float(np.trapezoid(abs(arr[:imin+1,7]-pre_p),t[:imin+1])/3600)
    drop=max(0.,pre_f-float(min(freq)));rocof=float(max(abs(arr[:,13])));vdev=float(max(abs(arr[:,0]-pre_v)));acdev=float(max(abs(arr[:,2]-110)))
    terms={'frequency':drop/.5,'rocof':rocof,'dc':vdev/(.05*pre_v),'ac':acdev/5.5,'recovery':None if recovery is None else recovery/5,'energy_total':energy/(5000*1.5/3600)}
    checks={'horizon':reached,'finite':bool(np.isfinite(arr).all()),'frequency_drop':drop<=b['frequency_drop_Hz'],'frequency_recovery':recovery is not None and recovery<=b['recovery_max_s'],'vdc_min':float(min(arr[:,0]))>=b['vdc_min_V'],'vdc_max':float(max(arr[:,0]))<=b['vdc_max_V'],'vdc_excursion':vdev<=b['vdc_excursion_fraction']*pre_v,'vac_min':float(min(arr[:,2]))>=b['vac_min_V'],'vac_max':float(max(arr[:,2]))<=b['vac_max_V'],'soc_min':float(min(arr[:,9]))>=b['soc_min'],'soc_max':float(max(arr[:,9]))<=b['soc_max'],'soh':float(min(arr[:,10]))>=b['soh_min'],'vpack_min':float(min(arr[:,8]))>=b['pack_voltage_min_V'],'vpack_max':float(max(arr[:,8]))<=b['pack_voltage_max_V'],'pack_current':float(max(abs(arr[:,3])))<=b['pack_current_abs_A']+1e-7,'bus_current':float(max(abs(arr[:,4])))<=b['bus_current_abs_A']+1e-7,'bus_power':float(max(abs(arr[:,6])))<=b['bus_power_abs_W']+1e-6,'modulation':float(max(arr[:,12]))<=b['modulation_max']+1e-9,'no_saturation':float(max(arr[:,11]))<.5}
    data.update(status='FEASIBLE' if all(checks.values()) else 'INFEASIBLE',checks=checks,objective_terms=terms,objective=sum(terms.values())/6 if recovery is not None else None,metrics={'frequency_nadir_Hz':float(min(freq)),'frequency_peak_Hz':float(max(freq)),'frequency_drop_Hz':drop,'rocof_abs_Hz_s':rocof,'recovery_s':recovery,'vdc_min_V':float(min(arr[:,0])),'vdc_max_V':float(max(arr[:,0])),'vdc_excursion_V':vdev,'vac_min_V':float(min(arr[:,2])),'vac_max_V':float(max(arr[:,2])),'pack_current_abs_A':float(max(abs(arr[:,3]))),'bus_current_abs_A':float(max(abs(arr[:,4]))),'bus_power_abs_W':float(max(abs(arr[:,6]))),'vpack_min_V':float(min(arr[:,8])),'vpack_max_V':float(max(arr[:,8])),'soc_min':float(min(arr[:,9])),'soc_max':float(max(arr[:,9])),'modulation_max':float(max(arr[:,12])),'saturation_fraction':float(np.mean(arr[:,11]>.5)),'p_ref_eff_min_W':float(min(arr[:,14])),'p_ref_eff_max_W':float(max(arr[:,14])),'p_ref_limited_fraction':float(np.mean(arr[:,14]<3999.999)),'energy_total_first_1p5_Wh':energy,'energy_incremental_first_1p5_Wh':incremental,'dc_balance_max_W':float(max(abs(arr[:,16])))},elapsed_s=time.time()-t0)
    return data,np.column_stack((t,arr))

def main():
    p=argparse.ArgumentParser();p.add_argument('--scenario',required=True);p.add_argument('--M',type=float,required=True);p.add_argument('--D',type=float,required=True);p.add_argument('--init-only',action='store_true');p.add_argument('--force',action='store_true');a=p.parse_args();conf=json.loads(DESIGN.read_text());s=next(x for x in conf['scenarios'] if x['id']==a.scenario)
    source_hash=hashlib.sha256(Path(__file__).read_bytes()+DESIGN.read_bytes()).hexdigest();tag=f"{s['id']}_M{a.M:g}_D{a.D:g}"+('_init' if a.init_only else '')
    out=OUT/'cases';out.mkdir(exist_ok=True);path=out/(tag+'.json')
    if path.exists() and not a.force:
        prior=json.loads(path.read_text())
        if prior.get('source_hash')==source_hash and prior.get('status') not in ('BLOCKED_ERROR',):print('CACHE',tag,prior['status']);return
    try:
        data,arr=run(s,a.M,a.D,conf,a.init_only);data.update(source_hash=source_hash,python=platform.python_version(),numpy=np.__version__,scipy=scipy.__version__,design_version=conf['protocol_version'])
        if arr is not None:np.savez_compressed(out/(tag+'.npz'),signals=arr,columns=np.array(['time_s','vdc_V','frequency_Hz','vac_V','i_pack_A','i_bus_A','p_pcc_W','p_bus_W','p_pack_W','v_pack_V','soc','soh','saturated','modulation','rocof_Hz_s','p_ref_eff_W','p_pv_W','dc_balance_W']))
    except Exception as e:data={'status':'BLOCKED_ERROR','scenario':s,'M':a.M,'D':a.D,'error':repr(e),'source_hash':source_hash}
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(data,indent=2)+'\n');os.replace(tmp,path);print(json.dumps({'tag':tag,'status':data['status'],'elapsed_s':data.get('elapsed_s'),'objective':data.get('objective'),'failed':[k for k,v in data.get('checks',data.get('initial_checks',{})).items() if not v]}),flush=True)
if __name__=='__main__':main()
