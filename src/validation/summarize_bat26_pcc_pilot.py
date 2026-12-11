"""Summarize pilot waveforms, RMS, crossings and post-step fast stability."""
import csv,json
import numpy as np
from scipy.integrate import cumulative_trapezoid
from scipy.interpolate import CubicSpline
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from validation.bat26_pcc_pilot import OUT, OLD, PROTOCOL, initialize
from validation.bat26_pcc_design import analyze
from validation.bat26_vsg_verification import physical_states, write_json


def metrics(t,v):
    low=v<104.5
    edges=np.flatnonzero(low[1:]!=low[:-1]); times=t[edges]+(104.5-v[edges])*(t[edges+1]-t[edges])/(v[edges+1]-v[edges])
    starts=list(times[~low[edges]]);ends=list(times[low[edges]])
    if low[0]:starts.insert(0,0.)
    if low[-1]:ends.append(t[-1])
    return float(sum(b-a for a,b in zip(starts,ends)))


def summarize(s,mode):
    step=json.loads((OUT/f"{s['id']}_{mode}_step.json").read_text())
    if step['status']=='BLOCKED_HORIZON':return dict(scenario=s['id'],mode=mode,status=step['status'])
    with np.load(OUT/f"{s['id']}_{mode}_trajectory.npz") as a:
        t=a['time_s'];y=a['rotating_states'].T;signals=a['signals'];control=a['controller']
        early=t<=.06;td=t[early];vd=signals[early,2];T=step['root']['period_s'];x0=np.asarray(step['root']['state']);omega=x0[10]
        dt=25e-6;pre=np.arange(-T,0,dt);post=np.arange(0,.05999,dt);grid=np.r_[pre,post]
        # v_pcc in physical abc, reconstructed from balanced filter states and known fixed load.
        from validation.bat26_pcc_pilot import Augmented
        m=Augmented(s,mode);m.base.load_profile=lambda t:3600.;load=m.base._load_at_time(0.)
        frac=load.l_h/(m.base.lcl.L2+load.l_h);coef=load.r_ohm-frac*(m.base.lcl.R2+load.r_ohm)
        z=CubicSpline(td,y[:,early],axis=1)(post);physical=physical_states(z,post,omega)
        vp=frac*physical[4:7]+coef*physical[7:10]
        prestate=physical_states(np.repeat(x0[:,None],len(pre),axis=1),pre,omega)
        load0=Augmented(s,mode).base._load_at_time(0.);r0=load0.l_h/(m.base.lcl.L2+load0.l_h)
        prevol=r0*prestate[4:7]+(load0.r_ohm-r0*(m.base.lcl.R2+load0.r_ohm))*prestate[7:10]
        volts=np.concatenate((prevol,vp),axis=1)
        rms=[]
        for phase in range(3):
            integ=np.r_[0,cumulative_trapezoid(volts[phase]**2,grid)]
            value=np.sqrt((np.interp(post,grid,integ)-np.interp(post-T,grid,integ))/T)
            rms.append(float(min(value)))
        duration=metrics(t,signals[:,2]);final=y[:,-1]
        slow=dict(s,soc=float(final[12])); seed=physical_states(final,1.,-final[11]); _,_,op=initialize(slow,mode,load_W=3600,throughput=float(final[14]),seed_state=seed)
        postmodal=analyze(slow,mode,op,load_W=3600) if op['success'] else {'status':'BLOCKED_ROOT'}
        write_json(OUT/f"{s['id']}_{mode}_post_floquet.json",dict(orbit=op,modal=postmodal))
        return dict(scenario=s['id'],mode=mode,status=step['status'],failures=','.join(step['failed']),vac_min_V=step['min_vac_V'],vac_min_time_s=step['min_vac_time_s'],vac_below_104p5_s=duration,rms_a_min_V=rms[0],rms_b_min_V=rms[1],rms_c_min_V=rms[2],pcc_final_W=step['pcc_final_W'],pref_final_W=step['pref_eff_final_W'],max_current_A=float(np.max(abs(physical_states(y,t,omega)[7:10]))),modulation_fraction=step['modulation_fraction'],dcdc_fraction=step['dcdc_fraction'],post_floquet=postmodal['status'],post_rho=postmodal.get('rho'))

if __name__=='__main__':
    rows=[summarize(s,mode) for mode in ('feedforward','pi') for s in PROTOCOL['scenarios'][:4]]
    with (OUT/'pilot_summary.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
    fig,axes=plt.subplots(2,2,figsize=(10,7),layout='constrained')
    for ax,s in zip(axes.ravel(),PROTOCOL['scenarios'][:4]):
        with np.load(OLD/s['id']/'sobol'/'trajectory.npz') as f:
            t=f['time_s'];sig=f['signals'];sel=t<=.02;ax.plot(t[sel]*1000,sig[sel,2],label='histórico')
        for mode in ('feedforward','pi'):
            with np.load(OUT/f"{s['id']}_{mode}_trajectory.npz") as f:
                t=f['time_s'];sig=f['signals'];sel=t<=.02;ax.plot(t[sel]*1000,sig[sel,2],label=mode)
        ax.axhline(104.5,color='black',ls=':');ax.set(title=s['id'],xlabel='Tiempo (ms)',ylabel='PCC (V)');ax.grid(alpha=.2)
    axes[0,0].legend();fig.savefig(OUT/'pilot_voltage.png',dpi=160)
    print(json.dumps(rows,indent=2))
