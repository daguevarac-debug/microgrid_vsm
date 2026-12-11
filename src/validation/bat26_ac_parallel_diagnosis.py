"""Independent parallel-RL switching audit driven by archived 15-state trajectories."""
import csv
import json
from pathlib import Path
import numpy as np
from scipy.integrate import solve_ivp, cumulative_trapezoid
from scipy.interpolate import CubicSpline
from microgrid import BalancedRLLoad
from validation.bat26_vsg_verification import OUT, PROTOCOL, model_for, physical_states

DEST = OUT.parent / 'bat26_vsg_ac_diagnosis'


def branches(i_total, initial_current, t, base, extra):
    """Exact decomposition; initial branch currents are i_total(0), zero."""
    alpha = extra.l_h / (base.l_h + extra.l_h)
    difference = (1-alpha)*initial_current[:, None]*np.exp(-base.r_ohm/base.l_h*t)
    i_base = alpha*i_total + difference
    return i_base, i_total-i_base


def run(case, dt=25e-6):
    s = next(s for s in PROTOCOL['scenarios'] if s['id'] == case)
    m = model_for(s, *PROTOCOL['strategies']['sobol'])
    d = json.loads((OUT/case/'sobol'/'verification.json').read_text())
    with np.load(OUT/case/'sobol'/'trajectory.npz') as f:
        mask = f['time_s'] <= .06
        t, x = f['time_s'][mask], f['states'][mask].T
    base = BalancedRLLoad.from_active_power(3000,m.load_power_factor,m.grid_v_ln_rms,m.grid_f_hz)
    extra = BalancedRLLoad.from_active_power(s['load_post_W']-3000,m.load_power_factor,m.grid_v_ln_rms,m.grid_f_hz)
    eq = BalancedRLLoad.from_active_power(s['load_post_W'],m.load_power_factor,m.grid_v_ln_rms,m.grid_f_hz)
    assert abs(base.r_ohm/base.l_h-extra.r_ohm/extra.l_h) < 1e-9
    lcl = m.lcl
    it = x[7:10]
    di = (x[4:7]-(lcl.R2+eq.r_ohm)*it)/(lcl.L2+eq.l_h)
    vpcc = eq.r_ohm*it+eq.l_h*di
    ib,ie = branches(it,it[:,0],t,base,extra)
    # Independent integration of two branch currents with common PCC and KCL.
    vc = CubicSpline(t,x[4:7],axis=1)
    def rhs(time,y):
        a,b = y[:3],y[3:]
        current = a+b
        v = (vc(time)/lcl.L2-lcl.R2*current/lcl.L2 + base.r_ohm*a/base.l_h + extra.r_ohm*b/extra.l_h)/(1/lcl.L2+1/base.l_h+1/extra.l_h)
        return np.r_[(v-base.r_ohm*a)/base.l_h,(v-extra.r_ohm*b)/extra.l_h]
    y0=np.r_[it[:,0],np.zeros(3)]
    solutions=[]
    for tol,step in ((1e-8,20e-6),(1e-10,10e-6)):
        sol=solve_ivp(rhs,(0,t[-1]),y0,method='DOP853',rtol=tol,atol=tol*1e-2,max_step=step,t_eval=t)
        if not sol.success or sol.t[-1] != t[-1]:
            raise RuntimeError(sol.message)
        solutions.append(sol.y)
    independent=solutions[-1]
    ia, ja = independent[:3], independent[3:]
    vp_independent = (x[4:7]/lcl.L2-lcl.R2*(ia+ja)/lcl.L2 + base.r_ohm*ia/base.l_h + extra.r_ohm*ja/extra.l_h)/(1/lcl.L2+1/base.l_h+1/extra.l_h)
    ebranches=.5*base.l_h*np.sum(ib**2,axis=0)+.5*extra.l_h*np.sum(ie**2,axis=0)
    eeq=.5*eq.l_h*np.sum(it**2,axis=0)
    einternal=ebranches-eeq
    p_res=base.r_ohm*np.sum(ib**2,axis=0)+extra.r_ohm*np.sum(ie**2,axis=0)
    dib=(vpcc-base.r_ohm*ib)/base.l_h
    die=(vpcc-extra.r_ohm*ie)/extra.l_h
    residual=np.sum(vpcc*it,axis=0)-p_res-base.l_h*np.sum(ib*dib,axis=0)-extra.l_h*np.sum(ie*die,axis=0)
    internal_loss=(base.r_ohm/base.l_h)*2*einternal
    assert np.max(abs(residual))<1e-8
    # One-cycle phase-a RMS uses a full reconstructed periodic prehistory.
    period=d['pre']['period_s']
    tt=np.arange(-period,.06000001,dt)
    pre=tt<0
    states=np.empty((15,len(tt)))
    states[:,pre]=physical_states(np.repeat(np.array(d['pre']['state'])[:,None],sum(pre),axis=1),tt[pre],d['pre']['state'][10])
    states[:,~pre]=CubicSpline(t,x,axis=1)(tt[~pre])
    voltage=np.empty((3,len(tt)))
    for mask,load in ((pre,base),(~pre,eq)):
        current=states[7:10,mask]
        dv=(states[4:7,mask]-(lcl.R2+load.r_ohm)*current)/(lcl.L2+load.l_h)
        voltage[:,mask]=load.r_ohm*current+load.l_h*dv
    integ=np.r_[0,cumulative_trapezoid(voltage[0]**2,tt)]
    rms=np.full(len(tt),np.nan)
    after=tt>=0
    ta=tt[after]
    rms[after]=np.sqrt((np.interp(ta,tt,integ)-np.interp(ta-period,tt,integ))/period)
    amplitude=np.linalg.norm(voltage,axis=0)/np.sqrt(3)
    # Refine intervals by linear interpolation of the sampled crossings.
    def stats(values):
        times=tt[after]; z=values[after]; low=z<104.5
        cross=times[:-1]+np.divide(104.5-z[:-1],z[1:]-z[:-1],out=np.zeros(len(z)-1),where=z[1:]!=z[:-1])*(times[1:]-times[:-1])
        edges=np.flatnonzero(low[1:]!=low[:-1]); transitions=cross[edges]
        starts=list(transitions[~low[edges]])
        ends=list(transitions[low[edges]])
        if low[0]: starts.insert(0,0.)
        if low[-1]: ends.append(times[-1])
        durations=sum(b-a for a,b in zip(starts,ends))
        j=int(np.argmin(z))
        return dict(min_V=float(z[j]),time_s=float(times[j]),below_s=float(durations),recovery_s=float(ends[-1]) if ends and not low[-1] else None,window_end_s=float(times[-1]))
    inverter=np.array([m.controller.modulator.modulate(st[11],st[0],m_max=min(m.controller.m_base,2*m.controller.modulator.v_pk/st[0])) for st in x.T]).T
    di1=(inverter-x[4:7]-lcl.R1*x[1:4])/lcl.L1
    dvc=(x[1:4]-it-x[4:7]/lcl.Rd)/lcl.Cf
    energy_rate=(lcl.L1*np.sum(x[1:4]*di1,axis=0)+lcl.Cf*np.sum(x[4:7]*dvc,axis=0)
                 +lcl.L2*np.sum(it*di,axis=0)+base.l_h*np.sum(ib*dib,axis=0)+extra.l_h*np.sum(ie*die,axis=0))
    power_balance=np.sum(inverter*x[1:4],axis=0)-(lcl.R1*np.sum(x[1:4]**2,axis=0)
        +lcl.R2*np.sum(it**2,axis=0)+np.sum(x[4:7]**2,axis=0)/lcl.Rd+p_res)-energy_rate
    with (DEST/f'{case}_trajectory.csv').open('w',newline='') as f:
        w=csv.writer(f,lineterminator='\n');w.writerow(['time_s','pcc_amplitude_V','phase_a_rms_cycle_V','bridge_amplitude_V','capacitor_amplitude_V','pcc_a_V','resistive_a_V','inductive_a_V','total_a_A','base_a_A','added_a_A','branch_energy_J','equivalent_energy_J','internal_energy_J','internal_loss_W'])
        for j in range(len(t)):
            ti=t[j];k=np.searchsorted(tt,ti);k=min(k,len(tt)-1)
            w.writerow([ti,np.linalg.norm(vpcc[:,j])/np.sqrt(3),rms[k],np.linalg.norm(inverter[:,j])/np.sqrt(3),np.linalg.norm(x[4:7,j])/np.sqrt(3),vpcc[0,j],eq.r_ohm*it[0,j],eq.l_h*di[0,j],it[0,j],ib[0,j],ie[0,j],ebranches[j],eeq[j],einternal[j],internal_loss[j]])
    return dict(case=case,period_s=period,instantaneous=stats(amplitude),phase_a_rms=stats(rms),
                rms_definition='phase a, trailing period of pre-event orbit, integral v_a^2',
                initial_internal_J=float(einternal[0]),final_internal_J=float(einternal[-1]),
                internal_dissipation_integral_J=float(np.trapezoid(internal_loss,t)),
                internal_balance_error_J=float(einternal[-1]-einternal[0]+np.trapezoid(internal_loss,t)),
                filter_and_load_balance_max_W=float(np.max(abs(power_balance))),
                kcl_error_A=float(np.max(abs(ib+ie-it))),kv_balance_W=float(np.max(abs(residual))),
                independent_current_error_A=float(np.max(abs(independent[:3]+independent[3:]-it))),
                independent_pcc_error_V=float(np.max(abs(vp_independent-vpcc))),
                branch_current_error_A=float(max(np.max(abs(independent[:3]-ib)),np.max(abs(independent[3:]-ie)))),
                solver_refinement_A=float(np.max(abs(solutions[1]-solutions[0]))),
                bridge_min_V=float(np.min(np.linalg.norm(inverter,axis=0)/np.sqrt(3))),
                bridge_max_V=float(np.max(np.linalg.norm(inverter,axis=0)/np.sqrt(3))),
                vdc_min_V=float(np.min(x[0])),vdc_max_V=float(np.max(x[0])))

if __name__=='__main__':
    DEST.mkdir(exist_ok=True,parents=True)
    data=[]
    for case in ('S1','H3','H4'):
        coarse=run(case,25e-6)
        fine=run(case,12.5e-6)
        fine['sampling_sensitivity']={name:{key:abs(fine[name][key]-coarse[name][key]) for key in ('min_V','time_s','below_s')} for name in ('instantaneous','phase_a_rms')}
        data.append(fine)
    (DEST/'parallel_results.json').write_text(json.dumps(data,indent=2)+'\n')
    print(json.dumps(data,indent=2))
