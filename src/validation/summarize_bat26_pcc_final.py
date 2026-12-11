"""Summarize completed PCC final verification without discarding cases."""
import csv,json,hashlib,platform
from pathlib import Path
import numpy as np
import scipy
from scipy.integrate import cumulative_trapezoid
from scipy.interpolate import CubicSpline
from validation.bat26_pcc_pilot import Augmented
from validation.bat26_vsg_verification import physical_states
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from validation.bat26_pcc_final import OUT, SCENARIOS, PROTOCOL
from validation.bat26_vsg_verification import write_json


def summarize():
    rows=[]
    for s in SCENARIOS:
        for mode in ('feedforward','pi'):
            path=OUT/f"{s['id']}_{mode}.json"
            d=json.loads(path.read_text())
            row=dict(case=s['id'],cohort='independent' if s['id'].startswith('J') else 'regression',mode=mode,status=d['status'],reason=d.get('reason',''),failed=','.join(d.get('failed',[])))
            for name in ('vac_min_V','vac_min_time_s','vac_max_V','frequency_min_Hz','rocof_max_Hz_s','pcc_final_W','pref_final_W','bridge_headroom_min_V','modulation_at_limit_fraction','request_exceeds_capacity_fraction','dcdc_saturated_fraction','ac_phase_peak_A'):
                row[name]=d.get(name)
            for stage in ('initial','post'):
                row[stage+'_status']=d.get(stage,{}).get('status','BLOCKED')
            for stage in ('pre_floquet','post_floquet'):
                row[stage+'_status']=d.get(stage,{}).get('status','BLOCKED')
                row[stage+'_rho']=d.get(stage,{}).get('rho')
            for k,v in d.get('margins',{}).items():row['margin_'+k]=v
            trace=OUT/f"{s['id']}_{mode}.npz"
            if trace.exists():
                with np.load(trace) as dat:
                    t,arr=dat['time_s'],dat['signals'];low=arr[:,2]<104.5
                    edges=np.flatnonzero(low[1:]!=low[:-1]);cross=t[edges]+(104.5-arr[edges,2])*(t[edges+1]-t[edges])/(arr[edges+1,2]-arr[edges,2]);starts=list(cross[~low[edges]]);ends=list(cross[low[edges]])
                    if low[0]:starts.insert(0,0.)
                    if low[-1]:ends.append(t[-1])
                    row['duration_below_104p5_s']=float(sum(b-a for a,b in zip(starts,ends)))
                    y=dat['rotating_states'].T; early=t<=.06
                    period=d['initial']['period_s'];dt=25e-6;pre=np.arange(-period,0,dt);post=np.arange(0,.05999,dt)
                    phase=np.deg2rad(s.get('phase_deg',0.)); x0=physical_states(np.array(d['initial_orbit']['state']),1.,phase);speed=x0[10]
                    before=physical_states(np.repeat(x0[:,None],len(pre),axis=1),pre,speed)
                    after=physical_states(CubicSpline(t[early],y[:,early],axis=1)(post),post,speed)
                    model=Augmented(s,mode);lcl=model.base.lcl;v=[]
                    for state,power in ((before,3000.),(after,s['load_post_W'])):
                        model.base.load_profile=lambda t:power
                        load=model.base._load_at_time(0);fraction=load.l_h/(lcl.L2+load.l_h)
                        v.append(fraction*state[4:7]+(load.r_ohm-fraction*(lcl.R2+load.r_ohm))*state[7:10])
                    voltage=np.concatenate(v,axis=1);gt=np.r_[pre,post];rms=[]
                    for phase_index in range(3):
                        area=np.r_[0,cumulative_trapezoid(voltage[phase_index]**2,gt)]
                        rms.append(float(min(np.sqrt((np.interp(post,gt,area)-np.interp(post-period,gt,area))/period))))
                    row['rms_phase_min_first60ms_V']=min(rms)
                    row['vdc_min_V']=float(min(arr[:,0]));row['vdc_max_V']=float(max(arr[:,0]));row['modulation_max']=float(max(arr[:,12]));row['bess_current_peak_A']=float(max(abs(arr[:,3])))
            rows.append(row)
    fields=list(dict.fromkeys(k for row in rows for k in row))
    with (OUT/'classification.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,lineterminator='\n');w.writeheader();w.writerows(rows)
    write_json(OUT/'summary.json',dict(protocol=PROTOCOL,rows=rows))
    fig,axes=plt.subplots(2,1,figsize=(10,8),layout='constrained')
    for k,mode in enumerate(('feedforward','pi')):
        chosen=[r for r in rows if r['mode']==mode]
        ax=axes[0];xx=np.arange(len(chosen))+(k-.5)*.18
        ax.scatter(xx,[r.get('vac_min_V',np.nan) or np.nan for r in chosen],label=mode)
        axes[1].scatter(xx,[r.get('bridge_headroom_min_V',np.nan) if r.get('bridge_headroom_min_V') is not None else np.nan for r in chosen],label=mode)
    axes[0].axhspan(104.5,115.5,color='green',alpha=.07);axes[0].axhline(104.5,color='black',ls=':');axes[0].set_ylabel('Mínimo PCC (V)');axes[0].legend()
    axes[1].axhline(0,color='black',ls=':');axes[1].set_ylabel('Margen de puente mínimo (V RMS)')
    for ax in axes:ax.set_xticks(range(len(SCENARIOS)),[s['id'] for s in SCENARIOS]);ax.grid(alpha=.2)
    fig.savefig(OUT/'comparison.png',dpi=160)
    plt.close(fig)
    fig,axes=plt.subplots(2,2,figsize=(10,7),layout='constrained')
    for ax,case in zip(axes.ravel(),('H3','H4','J2','J3')):
        for mode in ('feedforward','pi'):
            path=OUT/f'{case}_{mode}.npz'
            if not path.exists():continue
            with np.load(path) as data:
                time=data['time_s'];v=data['signals'][:,2];select=time<=.02
                ax.plot(1000*time[select],v[select],label=mode)
        ax.axhline(104.5,color='black',ls=':');ax.set(title=case,xlabel='Tiempo (ms)',ylabel='PCC (V)');ax.grid(alpha=.2)
    axes[0,0].legend();fig.savefig(OUT/'transients.png',dpi=160);plt.close(fig)
    return rows

if __name__=='__main__':
    print(json.dumps(summarize(),indent=2))
