"""LCL phasor and coupled periodic feasibility at nominal PCC voltage."""
import csv, json
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares
from scipy.integrate import solve_ivp
from microgrid import BalancedRLLoad
from validation.bat26_vsg_verification import PROTOCOL, model_for, frozen_rhs, write_json
from validation.run_bat26_vsg_periodic import IDX, S, DERS, J

OUT=Path(__file__).resolve().parents[2]/'outputs/analysis/bat26_vsg_pcc_control'


def phasor(model,power,frequency=60):
    load=BalancedRLLoad.from_active_power(power,model.load_power_factor,model.grid_v_ln_rms,model.grid_f_hz)
    w=2*np.pi*frequency
    pcc=110+0j
    i2=pcc/(load.r_ohm+1j*w*load.l_h)
    vc=pcc+(model.lcl.R2+1j*w*model.lcl.L2)*i2
    i1=i2+vc/model.lcl.Rd+1j*w*model.lcl.Cf*vc
    bridge=vc+(model.lcl.R1+1j*w*model.lcl.L1)*i1
    return dict(load_W=power,frequency_Hz=frequency,bridge_rms_V=abs(bridge),vdc_required_V=2*np.sqrt(2)*abs(bridge)/model.controller.m_base,pcc_W=float(3*np.real(pcc*np.conj(i2))))


def solve_case(s,power):
    model=model_for(s,126.400642,629.032697)
    model.load_profile=lambda t:power
    ctrl=model.controller
    mlimit=ctrl.m_base
    # Solve required unconstrained bridge setpoint. Electrical feasibility is checked separately.
    ctrl.m_base=2.0
    def unpack(z):
        x=np.zeros(15);x[IDX]=z[:-1]*S;x[12]=s['soc'];ctrl.modulator.v_ln_rms=z[-1]*110
        return x
    def residual(z):
        x=unpack(z)
        dx=np.asarray(model.system_dynamics(0.,x))
        for k in (1,4,7):dx[k:k+3]-=x[10]*(J@x[k:k+3])
        b=model.integrated_signals(0.,x)
        _,load,c=model._compute_step_control(0.,x[0],x[1:4],x[7:10],x[10],x[11],vc=x[4:7],soc_bess=b['soc_bess'],soh_bess=b['soh_bess'],i_bess_max_available=b['i_bess_max_available'],p_bess_dc_max_available=b['p_bess_dc_max_available'],p_bess_dc_actual=b['p_bus'])
        *_,v=model.plant.lcl_derivatives_with_rl_load(c.v_inv,x[1:4],x[4:7],x[7:10],load)
        return np.r_[dx[IDX]/DERS,(np.linalg.norm(v)/np.sqrt(3)-110)/110]
    x0=np.asarray(model.initial_state_with_bess())
    z=np.r_[x0[IDX]/S,1.03]
    lo=np.r_[205/340,np.repeat(-5.,3),np.repeat(-3.,3),np.repeat(-5.,3),350/377,-3.,.5]
    hi=np.r_[450/340,np.repeat(5.,3),np.repeat(3.,3),np.repeat(5.,3),410/377,3.,2.]
    fit=least_squares(residual,z,bounds=(lo,hi),xtol=1e-12,ftol=1e-12,gtol=1e-12,max_nfev=1200)
    x=unpack(fit.x);err=max(abs(residual(fit.x)));bridge=ctrl.modulator.v_ln_rms
    required=2*np.sqrt(2)*bridge/mlimit; margin=x[0]-required
    port=model.integrated_signals(0.,x)
    limits=PROTOCOL['bounds']
    checks={'vdc_range':limits['vdc_min_V']<=x[0]<=limits['vdc_max_V'],
            'soc':limits['soc_min']<=x[12]<=limits['soc_max'],
            'soh':port['soh_bess']>=limits['soh_min'],
            'vpack':limits['pack_voltage_min_V']<=port['v_pack']<=limits['pack_voltage_max_V'],
            'pack_current':abs(port['i_pack'])<=limits['pack_current_abs_A'],
            'bus_current':abs(port['i_bus'])<=limits['bus_current_abs_A'],
            'bus_power':abs(port['p_bus'])<=limits['bus_power_abs_W'],
            'no_saturation':not bool(port['dcdc_saturated']),
            'modulation':margin>=0}
    period=2*np.pi/x[10]
    sol=solve_ivp(frozen_rhs(model),(0,period),x,method='DOP853',rtol=2e-10,atol=2e-12,max_step=period/128)
    delta=sol.y[:,-1]-x;delta[11]-=2*np.pi
    return dict(scenario=s['id'],load_W=power,root_ok=bool(fit.success and err<1e-7),root_residual=float(err),nfev=fit.nfev,bridge_rms_V=float(bridge),vdc_V=float(x[0]),vdc_required_V=float(required),modulation_margin_V=float(margin),frequency_Hz=float(x[10]/(2*np.pi)),period_s=float(period),closure_max_scaled=float(max(abs(delta/np.r_[S[:11],1,1,1,1]))),soh=float(s['qeff_Ah']/66),state=x.tolist(),physical_checks=checks, electrical_initial_checks_pass=bool(fit.success and err<1e-7 and all(checks.values())),phasor=phasor(model,power,x[10]/(2*np.pi)))

if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    scenarios=PROTOCOL['scenarios'][:4]
    results=[solve_case(s,p) for s in scenarios for p in (3000,3600,4200)]
    write_json(OUT/'feasibility.json',{'method':'unconstrained periodic root then test physical modulation limit; no plant limit changes','results':results})
    with (OUT/'feasibility.csv').open('w',newline='') as f:
        fields=['scenario','load_W','root_ok','root_residual','bridge_rms_V','vdc_V','vdc_required_V','modulation_margin_V','frequency_Hz','electrical_initial_checks_pass']
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore',lineterminator='\n');w.writeheader();w.writerows(results)
    print(json.dumps(results,indent=2,default=lambda x:x.item()))
