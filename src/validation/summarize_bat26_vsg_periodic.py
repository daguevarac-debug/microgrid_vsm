"""Summarize completed paired runs; never infer results from missing files."""
import csv,json,sys
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
D=Path(__file__).resolve().parents[2]/'outputs/analysis/bat26_vsg_periodic'
metrics=['frequency_nadir_Hz','frequency_peak_Hz','rocof_abs_max_Hz_s','vdc_min_V','vdc_max_V','vac_min_V','vac_max_V','pack_current_abs_max_A','bus_power_abs_max_W','dc_balance_abs_max_W']
limits={'frequency_nadir_Hz':.001,'frequency_peak_Hz':.001,'rocof_abs_max_Hz_s':.02,'vdc_min_V':.1,'vdc_max_V':.1,'vac_min_V':.1,'vac_max_V':.1,'pack_current_abs_max_A':.05,'bus_power_abs_max_W':10.,'dc_balance_abs_max_W':1e-5}
rows=[];details=[]
fig,axs=plt.subplots(3,2,figsize=(11,9),sharex=True)
for i,t in enumerate((25,45,65)):
 for mode in ('historical','datasheet_consistent'):
    name=f'{mode}_{t}'
    base=json.loads((D/(name+'_base.json')).read_text()); fine=json.loads((D/(name+'_refined.json')).read_text())
    row={'temperature_C':t,'mode':mode,'initialization':base['initialization_status'],'Vdc_initial_V':base['orbit_vdc_min_V'],'pv_mean_initial_W':base['avg_pv_W'],'bus_mean_initial_W':base['avg_bus_W'],'pcc_mean_initial_W':base['avg_pcc_W'],'periodic_scaled_residual':base['periodic_residual']['scaled_total_residual_norm'],'rc_residual_V':base['rc_periodic_abs_V']}
    if 'step' not in base or 'step' not in fine:
       row.update({'status':'FAIL_INITIAL_AC_CAPABILITY' if base['initialization_status']=='NO_ADMISIBLE_AC_CAPABILITY' else 'BLOCKED','sensitivity':'BLOCKED','recovery':'BLOCKED','reason':'No se ejecutó escalón: inicialización no admisible o incompleta'});rows.append(row);continue
    b=base['step'];f=fine['step'];delta={k:abs(b[k]-f[k]) for k in metrics}
    sensitive=all(delta[k]<=limits[k] for k in metrics)
    rec=b['recovery_0p1Hz_0p5s'];rec2=f['recovery_0p1Hz_0p5s']
    sensitive &= (rec is None and rec2 is None) or (rec is not None and rec2 is not None and abs(rec-rec2)<=.005)
    feasible=b['vdc_min_V']>=base['vdc_min_nominal_ac_capability_V'] and b['pack_current_abs_max_A']<=10+1e-6 and b['bus_current_abs_max_A']<=20+1e-6 and b['bus_power_abs_max_W']<=5000+1e-6 and b['vac_min_V']>=104.5 and b['vac_max_V']<=115.5 and max(abs(b['vdc_min_V']-base['orbit_vdc_min_V']),abs(b['vdc_max_V']-base['orbit_vdc_min_V']))<=.05*base['orbit_vdc_min_V']
    freqpass=b['frequency_drop_from_pre_Hz']<=.5 and rec is not None and rec<=5
    if b['pre_uvlo_201_event']:status='BLOCKED'
    elif not feasible:status='FAIL'
    elif not sensitive or b['saturation_sample_fraction']>0:status='REVIEW'
    elif not freqpass:status='REVIEW'
    else:status='PASS'
    row.update({'status':status,'sensitivity':'PASS' if sensitive else 'REVIEW','recovery':rec if rec is not None else 'BLOCKED','saturation_fraction':b['saturation_sample_fraction'],'horizon_s':b['horizon_reached_s'],**{k:b[k] for k in metrics},'reason':'Métricas y límites definidos; PASS limitado al horizonte' if status=='PASS' else 'Revisar restricciones y/o sensibilidad'})
    details.append({'case':name,'deltas':delta,'tolerances':limits,'recovery_delta_s':abs(rec-rec2) if rec is not None and rec2 is not None else None,'sensitivity':row['sensitivity']})
    a=np.genfromtxt(D/(name+'_base.csv'),delimiter=',',names=True)
    axs[i,0].plot(a['time_s'],a['Vdc_V'],label=mode);axs[i,1].plot(a['time_s'],a['frequency_Hz'],label=mode)
    rows.append(row)
 for ax in axs[i]:ax.grid(alpha=.3)
 axs[i,0].set_ylabel(f'{t} °C: Vdc [V]');axs[i,1].set_ylabel('f [Hz]')
axs[0,0].legend();axs[-1,0].set_xlabel('Tiempo desde escalón [s]');axs[-1,1].set_xlabel('Tiempo desde escalón [s]');fig.tight_layout();fig.savefig(D/'periodic_step_comparison.svg')
svg=D/'periodic_step_comparison.svg';svg.write_text('\n'.join(line.rstrip() for line in svg.read_text().splitlines())+'\n')
fields=list(dict.fromkeys(k for r in rows for k in r))
with (D/'classification.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=fields,lineterminator='\n');w.writeheader();w.writerows(rows)
(D/'convergence.json').write_text(json.dumps({'criterion':'Absolute difference base/refined, exploratory tolerances; not proof of physical accuracy','comparisons':details},indent=2)+'\n')
print(json.dumps(rows,indent=2))
