"""Paired PV thermal regression; diagnostic finite horizon, not a stability proof."""
from pathlib import Path
import sys, json, platform, subprocess, csv, math
import numpy as np
import scipy
from scipy.integrate import solve_ivp
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
SRC=Path(__file__).resolve().parents[1]; ROOT=SRC.parent
sys.path.insert(0,str(SRC))
from controllers.gfm_controller import GFMController
from microgrid import MicrogridWithBESS
from pv_model import build_longi_500m_datasheet_consistent_array
from bess.leaf_48module_pack import Leaf48ModulePack
from validation.validate_bat26_55_n1_profile import build_battery, fixture_parameters
OUT=ROOT/'outputs/analysis/bat26_vsg_dynamic_regression'
OUT.mkdir(parents=True,exist_ok=True)

def build(mode,temp):
    pack=Leaf48ModulePack(q_init_case_ah=44.1)
    m=MicrogridWithBESS(controller=GFMController(p_ref=4000.,inertia_m=80.,damping_d=1500.),
        bess_model=build_battery(44.1),leaf_pack=pack,dcdc_parameters=fixture_parameters(pack),
        capacity_snapshot=pack.capacity(),aging_mode='blast',blast_profile_kind='synthetic',
        irradiance_profile=lambda t: 1000., temperature_profile=lambda t: temp,
        load_profile=lambda t: 3000. if t<.2 else 3600.)
    if mode=='datasheet_consistent':
        # Explicitly replace both references; no change to the public defaults.
        m.pv=build_longi_500m_datasheet_consistent_array()
        m.plant.pv=m.pv
    return m

def main():
    records=[]; series=[]
    for temp in (25.,45.,65.):
      baseline=None
      for mode in ('historical','datasheet_consistent'):
        model=build(mode,temp); x0=np.asarray(model.initial_state_with_bess(),float)
        if baseline is None: baseline=x0.copy()
        assert np.array_equal(x0,baseline) and model.controller_state_name=='omega'
        dx=model.system_dynamics(0,x0); t=np.linspace(0,.4,801)
        sol=solve_ivp(model.system_dynamics,(0,.4),x0,method='RK45',rtol=1e-6,atol=1e-9,max_step=1e-4,t_eval=t)
        if not sol.success or len(sol.t)!=len(t): raise RuntimeError(sol.message)
        rows=[]
        for j,tt in enumerate(t):
            x=sol.y[:,j]; b=model.integrated_signals(float(tt),x)
            _,load,control=model._compute_step_control(float(tt),x[0],x[1:4],x[7:10],x[10],x[11],vc=x[4:7],soc_bess=b['soc_bess'],soh_bess=b['soh_bess'],i_bess_max_available=b['i_bess_max_available'],p_bess_dc_max_available=b['p_bess_dc_max_available'],p_bess_dc_actual=b['p_bus'])
            *_,v=model.plant.lcl_derivatives_with_rl_load(control.v_inv,x[1:4],x[4:7],x[7:10],load)
            rows.append([tt,x[0],x[10]/(2*math.pi),math.sqrt(float(np.dot(v,v))/3),b['i_pack'],b['i_bus'],b['p_pcc'],b['p_bus'],x[0]*model.pv.ipv_from_vpv(max(x[0],0),G=1000,T_c=temp),b['dcdc_saturated'],control.m_ctrl])
        a=np.array(rows); post=a[a[:,0]>=.2]; pre=a[(a[:,0]>=.15)&(a[:,0]<.2)]
        fpre=pre[:,2].mean(); freq=post[:,2]; rocof=np.gradient(post[:,2],post[:,0]);
        rec={'temperature_cell_C':temp,'mode':mode,'solver_success':sol.success,'nfev':sol.nfev,'initial_state_equal':True,'initial_dVdc_V_s':float(dx[0]),'initial_domega_rad_s2':float(dx[10]),'initial_electrical_derivative_norm':float(np.linalg.norm(dx[1:10])), 'pre_Vdc_mean_V':float(pre[:,1].mean()),'pre_frequency_mean_Hz':float(fpre),'post_vdc_min_V':float(post[:,1].min()),'post_vdc_max_V':float(post[:,1].max()),'post_ac_rms_min_V':float(post[:,3].min()),'post_ac_rms_max_V':float(post[:,3].max()),'post_frequency_nadir_Hz':float(freq.min()),'post_frequency_peak_Hz':float(freq.max()),'post_rocof_abs_max_Hz_s':float(abs(rocof).max()),'post_overshoot_above_pre_Hz':float(max(0.,freq.max()-fpre)),'recovery_0p1Hz_0p5s':'NOT_EVALUABLE_horizon_0p2s','pack_current_abs_max_A':float(abs(a[:,4]).max()),'bus_current_abs_max_A':float(abs(a[:,5]).max()),'pcc_min_W':float(a[:,6].min()),'pcc_max_W':float(a[:,6].max()),'pv_pre_mean_W':float(pre[:,8].mean()),'dcdc_saturation_fraction_sampled':float(np.mean(a[:,9]>.5)),'modulation_max':float(a[:,10].max()),'status':'REVIEW'}
        records.append(rec)
        for row in rows: series.append([temp,mode,*row])
        print(json.dumps(rec),flush=True)
    fields=['temperature_C','mode','time_s','Vdc_V','frequency_Hz','pcc_rms_V','i_pack_A','i_bus_A','p_pcc_W','p_bus_W','p_pv_W','dcdc_saturated','modulation']
    with (OUT/'signals.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(fields);w.writerows(series)
    with (OUT/'metrics.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
    meta={'base_commit':'cfb4b0b8571d59ac89efba87ca9bbb1f779814b3','command':'python src/validation/run_bat26_vsg_dynamic_regression.py','python':platform.python_version(),'numpy':np.__version__,'scipy':scipy.__version__,'matplotlib':matplotlib.__version__,'solver':'RK45 rtol=1e-6 atol=1e-9 max_step=1e-4 s','case':'1000 W/m2, constant cell temperature; 3000 to 3600 W at 0.2 s, total 0.4 s; SOC=0.6','records':records}
    (OUT/'results.json').write_text(json.dumps(meta,indent=2)+'\n')
    fig,ax=plt.subplots(3,2,figsize=(11,9),sharex=True)
    ar=np.asarray(series,dtype=object)
    for i,temp in enumerate((25.,45.,65.)):
      for mode in ('historical','datasheet_consistent'):
        v=ar[(ar[:,0]==temp)&(ar[:,1]==mode)]; ax[i,0].plot(v[:,2].astype(float),v[:,3].astype(float),label=mode);ax[i,1].plot(v[:,2].astype(float),v[:,4].astype(float),label=mode)
      ax[i,0].set_ylabel(f'{temp:g} °C: Vdc [V]');ax[i,1].set_ylabel('f [Hz]')
      for q in ax[i]:q.axvline(.2,color='k',ls=':',lw=.7);q.grid(alpha=.3)
    ax[0,0].legend();ax[-1,0].set_xlabel('t [s]');ax[-1,1].set_xlabel('t [s]');fig.tight_layout();fig.savefig(OUT/'comparison.svg');plt.close(fig)
if __name__=='__main__': main()
