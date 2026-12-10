"""Phase-anchored frozen-SoC periodic initialization and paired step regression."""
from __future__ import annotations
import argparse, json, math, os, platform, sys, time
from pathlib import Path
import numpy as np
import scipy
from scipy.optimize import least_squares
from scipy.integrate import solve_ivp
SRC=Path(__file__).resolve().parents[1];sys.path.insert(0,str(SRC))
from validation.run_bat26_vsg_dynamic_regression import build
from validation.validate_objective2_small_signal_stability import periodic_residual, build_state_scales
OUT=SRC.parent/'outputs/analysis/bat26_vsg_periodic'; OUT.mkdir(parents=True,exist_ok=True)
# Cartesian balanced rotations on the abc subspace; valid for sine and cosine.
J=np.array([[0,-1,1],[1,0,-1],[-1,1,0]])/np.sqrt(3.)
IDX=np.r_[0:11,13]
S=np.r_[340.,np.repeat(20.,3),np.repeat(250.,3),np.repeat(20.,3),377.,1.]
DERS=np.r_[1e4,np.repeat(1e5,3),np.repeat(1e5,3),np.repeat(1e5,3),100.,1.]

def unpack(z):
    x=np.zeros(15);x[IDX]=z*S;x[11]=0.;x[12]=.6;x[14]=0.;return x

def residual(z,m):
    x=unpack(z);d=np.array(m.system_dynamics(0.,x)); omega=x[10]
    for b in (1,4,7):d[b:b+3]-=omega*(J@x[b:b+3])
    return d[IDX]/DERS

def rootcase(mode,temp):
    m=build(mode,temp);m.load_profile=lambda t:3000.
    z= np.array(m.initial_state_with_bess())[IDX]/S
    low=np.r_[205./340,np.repeat(-5.,3),np.repeat(-3.,3),np.repeat(-5.,3),350./377,-3.]
    high=np.r_[450./340,np.repeat(5.,3),np.repeat(3.,3),np.repeat(5.,3),410./377,3.]
    sol=least_squares(residual,z,args=(m,),bounds=(low,high),xtol=1e-12,ftol=1e-12,gtol=1e-12,max_nfev=1500)
    x=unpack(sol.x); r=residual(sol.x,m)
    print(json.dumps({'stage':'root','mode':mode,'T':temp,'success':sol.success,'status':sol.message,'nfev':sol.nfev,'residual_max':float(np.max(abs(r))),'Vdc':x[0],'f':x[10]/(2*np.pi),'vrc':x[13]}),flush=True)
    return m,x,sol,r

def frozen_rhs(m):
    def rhs(t,x):
        d=np.asarray(m.system_dynamics(t,x));d[12]=0.;d[14]=0.;return d
    return rhs

def main():
    p=argparse.ArgumentParser();p.add_argument('--mode',choices=['historical','datasheet_consistent'],required=True);p.add_argument('--temp',type=int,choices=[25,45,65],required=True);p.add_argument('--level',choices=['base','refined'],default='base');p.add_argument('--root-only',action='store_true'); a=p.parse_args()
    mode,temp=a.mode,a.temp; tag=f'{mode}_{temp}_{a.level}';beg=time.time()
    m,x,root,r=rootcase(mode,temp);period=2*np.pi/x[10]
    tol={'rtol':1e-6,'atol':1e-9,'max_step':1e-4} if a.level=='base' else {'rtol':2e-7,'atol':2e-10,'max_step':5e-5}
    T=np.linspace(0,period,101)
    orbit=solve_ivp(frozen_rhs(m),(0,period),x,t_eval=T,**tol)
    if not orbit.success:raise RuntimeError(orbit.message)
    xx=orbit.y[:,-1];scales=build_state_scales(12);per=periodic_residual(x[:12],xx[:12],scales)
    rc_error=abs(xx[13]-x[13]);sig=[m.integrated_signals(float(t),orbit.y[:,i]) for i,t in enumerate(T)]
    pv=np.array([orbit.y[0,i]*m.pv.ipv_from_vpv(orbit.y[0,i],1000,temp) for i in range(len(T))])
    bus=np.array([s['p_bus'] for s in sig]);bridge=np.array([s['p_bridge'] for s in sig]);pcc=np.array([s['p_pcc'] for s in sig]);vdc=orbit.y[0]
    dx=np.array([m.system_dynamics(float(t),orbit.y[:,i])[0] for i,t in enumerate(T)])
    # DC input minus inverter DC demand and capacitor energy rate, using plant's own inverter current.
    inv=np.array([m.power_signals(float(t),orbit.y[:,i])[2] for i,t in enumerate(T)]) if False else None
    # Full integrated_signals gives bridge AC power; inverter DC power includes efficiency/UVLO.
    idc=[]
    for i,t in enumerate(T):
        y=orbit.y[:,i];b=sig[i]
        _,_,c=m._compute_step_control(float(t),y[0],y[1:4],y[7:10],y[10],y[11],vc=y[4:7],soc_bess=b['soc_bess'],soh_bess=b['soh_bess'],i_bess_max_available=b['i_bess_max_available'],p_bess_dc_max_available=b['p_bess_dc_max_available'],p_bess_dc_actual=b['p_bus'])
        idc.append(c.idc_inv)
    idc=np.array(idc); balance=pv+bus-vdc*idc-vdc*m.dcp.Cdc*dx
    trap=np.trapezoid
    av=lambda z:float(trap(z,T)/period)
    maxsat=max(s['dcdc_saturated'] for s in sig);maxcurrent=max(abs(s['i_pack']) for s in sig)
    criteria={'root_residual_le_1e-7':float(np.max(abs(r)))<1e-7,'periodic_floquet_legacy':bool(per['periodic_enough']),'rc_periodic_le_1e-5V':bool(rc_error<1e-5),'dc_balance_max_le_1e-5W':bool(max(abs(balance))<1e-5),'finite':bool(np.isfinite(orbit.y).all()),'vdc_above_201V':bool(min(vdc)>201),'vdc_nominal_ac_capability':bool(min(vdc)>=m.vdc_min_required),'bus_current_le_20A':bool(max(abs(q['i_bus']) for q in sig)<=20+1e-7),'bus_power_le_5kW':bool(max(abs(q['p_bus']) for q in sig)<=5000+1e-6),'pack_current_le_10A':bool(maxcurrent<=10+1e-7),'converter_not_saturated':bool(maxsat<.5),'soc_and_soh_valid':bool(.1<=x[12]<=.9 and .5<=sig[0]['soh_bess']<=1)}
    info={'mode':mode,'temperature_C':temp,'level':a.level,'root_success':bool(root.success),'root_message':root.message,'root_nfev':root.nfev,'root_residual_max':float(max(abs(r))),'period_s':float(period),'state_phase0':x.tolist(),'periodic_residual':per,'rc_periodic_abs_V':float(rc_error),'avg_pv_W':av(pv),'avg_bus_W':av(bus),'avg_dc_inverter_W':av(vdc*idc),'avg_pcc_W':av(pcc),'avg_bridge_W':av(bridge),'avg_capacitor_W':av(vdc*m.dcp.Cdc*dx),'dc_balance_max_W':float(max(abs(balance))),'dc_balance_mean_W':av(balance),'vdc_min_nominal_ac_capability_V':m.vdc_min_required,'orbit_vdc_min_V':float(min(vdc)),'orbit_vdc_max_V':float(max(vdc)),'pack_current_max_A':maxcurrent,'saturation':maxsat,'criteria':criteria,'initialization_status':'PASS' if all(criteria.values()) else ('NO_ADMISIBLE_AC_CAPABILITY' if not criteria['vdc_nominal_ac_capability'] else 'REVIEW'),'settings':tol,'python':platform.python_version(),'numpy':np.__version__,'scipy':scipy.__version__}
    path=OUT/(tag+'.json');path.write_text(json.dumps(info,indent=2)+'\n')
    print(json.dumps({'stage':'periodic','tag':tag,**{k:info[k] for k in ('initialization_status','avg_pv_W','avg_bus_W','avg_pcc_W','criteria')}}),flush=True)
    if a.root_only or not all(criteria.values()):return
    # Isolate the discontinuity: initial periodic orbit at phase zero, load step applied at t=0.
    m.load_profile=lambda t:3600.
    def event(t,y):return y[0]-201.
    event.terminal=True;event.direction=-1
    t=np.linspace(0,1.5,3001);s=solve_ivp(m.system_dynamics,(0,1.5),x,t_eval=t,events=event,**tol)
    if not s.success:raise RuntimeError(s.message)
    arr=[]
    for i,t0 in enumerate(s.t):
        y=s.y[:,i];b=m.integrated_signals(float(t0),y)
        _,load,c=m._compute_step_control(float(t0),y[0],y[1:4],y[7:10],y[10],y[11],vc=y[4:7],soc_bess=b['soc_bess'],soh_bess=b['soh_bess'],i_bess_max_available=b['i_bess_max_available'],p_bess_dc_max_available=b['p_bess_dc_max_available'],p_bess_dc_actual=b['p_bus'])
        *_,v=m.plant.lcl_derivatives_with_rl_load(c.v_inv,y[1:4],y[4:7],y[7:10],load)
        dp=np.asarray(m.system_dynamics(float(t0),y));ppv=y[0]*m.pv.ipv_from_vpv(max(y[0],0),1000,temp)
        arr.append([t0,y[0],y[10]/(2*np.pi),np.linalg.norm(v)/np.sqrt(3),b['i_pack'],b['i_bus'],b['p_pcc'],b['p_bus'],ppv,b['dcdc_saturated'],c.m_ctrl,dp[10]/(2*np.pi),ppv+b['p_bus']-y[0]*c.idc_inv-y[0]*m.dcp.Cdc*dp[0],y[12],b['soh_bess']])
    ar=np.asarray(arr); np.savetxt(OUT/(tag+'.csv'),ar,delimiter=',',header='time_s,Vdc_V,frequency_Hz,vac_rms_V,i_pack_A,i_bus_A,p_pcc_W,p_bus_W,p_pv_W,saturated,modulation,rocof_Hz_s,dc_balance_W,soc,soh',comments='')
    f=ar[:,2];inside=abs(f-60)<=.1;recovery=None; samples=1000
    for i in range(max(0,len(inside)-samples)):
        if np.all(inside[i:i+samples+1]):recovery=float(ar[i,0]);break
    info['step']={'solver_success':bool(s.success),'nfev':s.nfev,'horizon_reached_s':float(s.t[-1]),'pre_uvlo_201_event':bool(len(s.t_events[0])),'frequency_nadir_Hz':float(min(f)),'frequency_peak_Hz':float(max(f)),'frequency_drop_from_pre_Hz':float(x[10]/(2*np.pi)-min(f)),'rocof_abs_max_Hz_s':float(max(abs(ar[:,11]))),'vdc_min_V':float(min(ar[:,1])),'vdc_max_V':float(max(ar[:,1])),'vac_min_V':float(min(ar[:,3])),'vac_max_V':float(max(ar[:,3])),'recovery_0p1Hz_0p5s':recovery,'recovery_status':'PASS' if recovery is not None else 'BLOCKED_insufficient_or_unmet','pack_current_abs_max_A':float(max(abs(ar[:,4]))),'bus_current_abs_max_A':float(max(abs(ar[:,5]))),'bus_power_abs_max_W':float(max(abs(ar[:,7]))),'saturation_sample_fraction':float(np.mean(ar[:,9]>.5)),'modulation_max':float(max(ar[:,10])),'dc_balance_abs_max_W':float(max(abs(ar[:,12]))),'soc_end':float(ar[-1,13]),'elapsed_s':time.time()-beg}
    path.write_text(json.dumps(info,indent=2)+'\n');print(json.dumps({'stage':'step','tag':tag,**info['step']}),flush=True)
if __name__=='__main__':main()
