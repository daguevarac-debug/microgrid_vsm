"""Produce tables, figures and auditable individual/aggregate fixed-strategy verdicts."""
from __future__ import annotations

import csv
import hashlib
import json
import platform
from collections import Counter

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import scipy
from validation.bat26_vsg_verification import NAMES, OUT, PROTOCOL, ROOT, jobs, write_json

PRIORITY = ['PASS','REVIEW','BLOCKED','FAIL']
COLORS = {'historical':'#415677','grid':'#cf681c','sobol':'#00816c'}


def worst(verdicts):
    return max(verdicts,key=PRIORITY.index)


def table(name, rows):
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with (OUT/name).open('w',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=fields,lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def read(directory,name):
    return json.loads((directory/name).read_text())


def classify(pre,step,post,stability,agreement):
    if pre['verdict']!='PASS':
        return pre['verdict'], 'inadmissible initial orbit' if pre['verdict']=='FAIL' else 'numerical initialization'
    if step['verdict']=='BLOCKED':
        return 'BLOCKED','incomplete or invalid integration'
    stages = [pre['verdict'],step['verdict'],post['verdict']]
    reasons = list(step.get('failed',[]))
    if post['verdict']!='PASS':
        reasons.append('post orbit '+post['verdict'])
    for key in ('pre','post'):
        if stability[key]['verdict']!='PASS':
            reasons.append(key+' Floquet '+stability[key]['verdict'])
        stages.append(stability[key]['verdict'])
    if not agreement:
        stages.append('REVIEW')
        reasons.append('minimum needs numerical review')
    return worst(stages),', '.join(reasons)


def summaries():
    matrix, margins, modes, points, sensitivity, time_history = [],[],[],[],[],[]
    for k,s in jobs():
        directory = OUT/s['id']/k
        data = read(directory,'verification.json')
        floquet = read(directory,'floquet.json')
        abc_map = read(directory,'abc_map_check.json')
        for stage,result in abc_map.items():
            if result['max_error'] > 5e-4:
                floquet[stage]['verdict']='REVIEW'
                floquet[stage]['reasons'].append('abc directional map discrepancy')
        pre,step,post = data['pre'],data.get('step',{}),data.get('post',{})
        keys = dict(case=s['id'],strategy=k)
        row = dict(**keys,M=data['parameters'][0],D=data['parameters'][1],
                   cohort='independent' if s['id'][0]=='H' else 'design',
                   retirement_diagnostic=s['qeff_Ah']==33,nominal_RL_W=s['load_post_W'],
                   initial=pre['verdict'],dynamic=step.get('verdict','BLOCKED'),
                   post=post.get('verdict','BLOCKED'),floquet_pre=floquet['pre']['verdict'],
                   floquet_post=floquet['post']['verdict'])
        agreement = True
        if step.get('verdict') in ('PASS','FAIL'):
            abc = read(directory,'abc_check.json')
            vac = step['ac_dense']['min']['value_V']
            ref = abc['fine']['ac']['min']['value_V']
            # The abc comparison covers one cycle. Only compare coincident extrema.
            inside = step['ac_dense']['min']['time_s'] < abc['horizon_s']
            diff = abs(vac-ref) if inside else None
            agreement = inside and diff < 1e-3
            legacy_path = ROOT/'outputs/analysis/bat26_vsg_optimization/cases'/f"{s['id']}_M{data['parameters'][0]}_D{data['parameters'][1]}.npz"
            if s['id'][0]=='S' and k in ('historical','grid'):
                with np.load(legacy_path) as legacy:
                    previous = legacy['signals']
                row['prior_sampled_vac_min_V'] = float(previous[:,3].min())
                row['prior_sampled_vs_current_500us_V'] = abs(row['prior_sampled_vac_min_V']-step['vac_min_legacy_grid_V'])
            row.update(horizon_s=step['horizon_s'],vac_min_V=vac,
                       vac_low_margin_V=step['margins']['vac_low_V'],
                       vac_max_V=step['ac_dense']['max']['value_V'],
                       t_vac_min_ms=1000*step['ac_dense']['min']['time_s'],
                       vac_min_500us_V=step['vac_min_legacy_grid_V'],
                       abc_min_V=ref,abc_vs_rotating_V=diff,
                       abc_tolerance_delta_V=abs(ref-abc['coarse']['ac']['min']['value_V']),
                       nadir_Hz=step['signal_min']['frequency_Hz'],rocof_Hz_s=step['rocof_abs_Hz_s'],
                       recovery_s=step['recovery_s'],vdc_min_V=step['signal_min']['vdc_V'],
                       vdc_max_V=step['signal_max']['vdc_V'],pcc_pre_W=pre['mean']['p_pcc_W'],
                       pcc_final_W=step['final_100ms']['p_pcc_W'],
                       ref_final_W=step['final_100ms']['p_ref_eff_W'],
                       pcc_gap_to_nominal_W=s['load_post_W']-step['final_100ms']['p_pcc_W'],
                       ref_min_W=step['signal_min']['p_ref_eff_W'],ref_max_W=step['signal_max']['p_ref_eff_W'],
                       saturates=bool(step['signal_max']['saturated']))
            with np.load(directory/'trajectory.npz') as trajectory:
                t,a=trajectory['time_s'],trajectory['signals']
                assert t[0]==0 and t[-1]==PROTOCOL['horizon_s'] and np.all(np.diff(t)>0)
                assert a.shape==(len(t),17) and np.isfinite(a).all()
                early=t<=1.5
                pack=a[early,7]
                row.update(energy_abs_first1p5_Wh=np.trapezoid(abs(pack),t[early])/3600,
                           energy_incremental_first1p5_Wh=np.trapezoid(abs(pack-pre['mean']['p_pack_W']),t[early])/3600,
                           pack_current_abs_A=max(abs(a[:,3])),bus_current_abs_A=max(abs(a[:,4])),
                           bus_power_abs_W=max(abs(a[:,6])),pack_voltage_min_V=min(a[:,8]),
                           pack_voltage_max_V=max(a[:,8]),modulation_peak=max(a[:,12]),
                           dc_balance_abs_W=max(abs(a[:,16])),
                           ref_limited_all_samples=bool(np.all(a[:,14]<PROTOCOL['p_ref_W'])))
                y=trajectory['states']
                assert y.shape==(len(t),15) and np.isfinite(y).all()
                times=np.unique(np.r_[np.arange(0,.005,25e-6),np.arange(.005,.061,.001),
                                      np.arange(.08,5.701,.02),5.7])
                for j in np.unique(np.searchsorted(t,np.round(times,12)).clip(max=len(t)-1)):
                    time_history.append(dict(**keys,time_s=t[j],**dict(zip(trajectory['columns'],a[j]))))
        if k=='sobol' and s['id'] in ('H1','H4') and 'vac_min_V' in row:
            full = read(directory,'full_abc_check.json')
            row['full_abc_min_delta_V'] = abs(full['ac_dense']['min']['value_V']-row['vac_min_V'])
            agreement = agreement and full['horizon_s']==PROTOCOL['horizon_s'] and row['full_abc_min_delta_V']<1e-3
        row['verdict'],row['reason']=classify(pre,step,post,floquet,agreement)
        for stage,op in [('pre',pre),('step',step),('post',post)]:
            for name,value in op.get('margins',{}).items():
                margins.append(dict(**keys,stage=stage,constraint=name,margin=value))
        for stage in ('pre','post'):
            op = data.get(stage,{})
            v = floquet[stage]
            point = dict(**keys,stage=stage,orbit=op.get('verdict','BLOCKED'),floquet=v['verdict'],
                         period_s=op.get('period_s'),root_residual=op.get('root_residual'),
                         closure=op.get('closure',{}).get('max_abs_scaled_residual'),
                         rc_closure_V=op.get('rc_closure_V'))
            if 'modes' in v:
                dominant = next(z for z in v['modes'] if not z['phase'])
                point.update(abc_map_action_error=abc_map[stage]['max_error'],rho=v['rho_transverse'],margin=v['margin'],alpha_per_s=v['max_exponent_per_s'],
                             phase_error=v['phase_residual'],overlap=v['phase_overlap'],
                             dominant=dominant['dominant_states'],notes=', '.join(v['reasons']))
                for i,z in enumerate(v['modes']):
                    modes.append(dict(**keys,stage=stage,index=i,**z))
                for name,errors in v['sensitivity'].items():
                    sensitivity.append(dict(**keys,stage=stage,comparison=name,**errors))
            points.append(point)
        matrix.append(row)
    for name,rows in [('classification.csv',matrix),('margins.csv',margins),('modes.csv',modes),
                      ('orbits.csv',points),('sensitivity.csv',sensitivity),('trajectory_excerpt.csv',time_history)]:
        table(name,rows)
    by_strategy={k:worst(r['verdict'] for r in matrix if r['strategy']==k and r['cohort']=='independent')
                 for k in PROTOCOL['strategies']}
    write_json(OUT/'summary.json',dict(independent_by_strategy=by_strategy,global_verdict=worst(by_strategy.values()),
               cases=matrix,counts=dict(Counter(r['verdict'] for r in matrix)),
               N4_historical=dict(verdict='BLOCKED',horizon_s=1.2,diagnostic_V=201,UVLO_V=200)))
    return matrix, points, modes


def figures(matrix,points,modes):
    fig,axes=plt.subplots(2,1,figsize=(10,7),layout='constrained')
    for i,(k,color) in enumerate(COLORS.items()):
        rows=[r for r in matrix if r['strategy']==k and 'vac_min_V' in r]
        xs=np.arange(len(rows))+(i-1)*.16
        axes[0].scatter(xs,[r['vac_min_V'] for r in rows],s=32,label=k,color=color)
        axes[0].scatter(xs,[r['vac_min_500us_V'] for r in rows],s=32,marker='x',color=color)
        axes[1].scatter(xs,[r['pcc_final_W'] for r in rows],s=32,color=color)
    labels=[s['id'] for s in PROTOCOL['scenarios']]
    for ax in axes:
        ax.set_xticks(range(len(labels)),labels)
        ax.grid(alpha=.2)
    axes[0].axhline(104.5,ls='--',color='black',lw=.9)
    axes[0].set(ylabel='Mínimo AC en PCC (V)',title='Mínimo interpolado (●) y mínimo muestreado a 0,5 ms (×)')
    axes[0].legend(ncol=3)
    axes[1].scatter(range(len(labels)),[s['load_post_W'] for s in PROTOCOL['scenarios']],
                    marker='_',s=120,color='black',label='Carga nominal R-L')
    axes[1].set(ylabel='Potencia activa (W)',title='PCC medio en los últimos 100 ms')
    axes[1].legend()
    fig.savefig(OUT/'comparison.png',dpi=165)
    plt.close(fig)
    fig,axes=plt.subplots(1,2,figsize=(10,4.8),layout='constrained')
    ang=np.linspace(0,2*np.pi,501)
    for ax in axes:
        ax.plot(np.cos(ang),np.sin(ang),'k--',lw=.8)
        ax.grid(alpha=.2)
        ax.set(xlabel='Re(μ)',ylabel='Im(μ)')
    for k,color in COLORS.items():
        z=[v for v in modes if v['strategy']==k and not v['phase']]
        for ax in axes:
            ax.scatter([v['mu_real'] for v in z],[v['mu_imag'] for v in z],s=12,color=color,alpha=.6,label=k)
            ax.scatter(1,0,marker='+',color='black',s=60)
    axes[0].set(aspect='equal',title='Espectro rápido · órbitas previas y posteriores')
    axes[0].legend()
    axes[1].set(xlim=(.99945,1.00005),ylim=(-.0003,.0003),title='Polarización RC y tangente de fase (+)')
    axes[1].ticklabel_format(useOffset=False)
    fig.savefig(OUT/'floquet.png',dpi=165)
    plt.close(fig)
    fig,axes=plt.subplots(4,2,figsize=(12,10),layout='constrained')
    for col,case in enumerate(['H1','H4']):
        for k,color in COLORS.items():
            path=OUT/case/k/'trajectory.npz'
            if not path.exists():
                continue
            with np.load(path) as dat:
                t,a=dat['time_s'],dat['signals']
                early=t<=.011
                axes[0,col].plot(t[early]*1000,a[early,2],color=color,label=k,alpha=.85)
                axes[1,col].plot(t,a[:,1],color=color)
                axes[2,col].plot(t,a[:,0],color=color)
                axes[3,col].plot(t,a[:,5],color=color)
                axes[3,col].plot(t,a[:,14],color=color,ls='--')
        axes[0,col].axhline(104.5,color='black',ls=':',lw=.9)
        axes[0,col].set(title=case,xlabel='Desde el escalón (ms)')
        axes[3,col].set_xlabel('Desde el escalón (s)')
        axes[0,col].legend()
    for pair,label in zip(axes,['AC en PCC (V)','Frecuencia (Hz)','Bus DC (V)','PCC / ref. efectiva discontinua (W)']):
        pair[0].set_ylabel(label)
        for ax in pair:
            ax.grid(alpha=.2)
    fig.savefig(OUT/'transients.png',dpi=165)
    plt.close(fig)


def manifest():
    files=[p for p in OUT.rglob('*') if p.is_file() and p.name!='manifest.json']
    files.extend((ROOT/'src/validation').glob('*vsg*verification*.py'))
    files.extend(ROOT/'src/validation'/name for name in ('bat26_vsg_abc_check.py','bat26_vsg_fast_floquet.py','bat26_vsg_full_check.py','bat26_vsg_map_check.py'))
    hashes={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(files)}
    write_json(OUT/'manifest.json',dict(base=PROTOCOL['base'],frozen_protocol_commit='eb15761',
               python=platform.python_version(),numpy=np.__version__,scipy=scipy.__version__,
               matplotlib=matplotlib.__version__,fast_state_order=NAMES,sha256=hashes))


if __name__=='__main__':
    figures(*summaries())
    manifest()
