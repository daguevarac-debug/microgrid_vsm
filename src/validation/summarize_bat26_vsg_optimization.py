"""Aggregate cache into robust objectives, Pareto sets, weight sensitivity and maps."""
import csv,json,itertools
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
D=Path(__file__).resolve().parents[2]/'outputs/analysis/bat26_vsg_optimization'
C=json.loads((D/'design.json').read_text()); ids=[s['id'] for s in C['scenarios']]
K=['frequency','rocof','dc','ac','recovery','energy_total']
def read(s,m,d,init=False):
 p=D/'cases'/f'{s}_M{m:g}_D{d:g}{"_init" if init else ""}.json'
 return json.loads(p.read_text()) if p.exists() else None
def summarize(points,label):
 rows=[];by={}
 for m,d in points:
  runs=[read(s,m,d) for s in ids]; inits=[read(s,m,d,True) for s in ids]
  if any(x and x['status']=='INFEASIBLE_INITIAL' for x in inits):status='INFEASIBLE_INITIAL'
  elif any(x and x['status'].startswith('BLOCKED') for x in inits):status='BLOCKED_INITIAL'
  elif any(x is None for x in runs):status='PENDING'
  elif all(x['status']=='FEASIBLE' for x in runs):status='FEASIBLE'
  elif any(x['status'].startswith('BLOCKED') for x in runs):status='BLOCKED_DYNAMIC'
  else:status='INFEASIBLE'
  row={'stage':label,'M':m,'D':d,'status':status,'complete_cases':sum(x is not None for x in runs)}
  if status=='FEASIBLE':
   terms=np.array([[x['objective_terms'][k] for k in K] for x in runs]);row.update(objective=float(max(terms@np.ones(6)/6)),worst_scenario=ids[int(np.argmax(terms@np.ones(6)/6))]);by[(m,d)]=terms
   row.update({f'worst_{k}':float(max(terms[:,i])) for i,k in enumerate(K)})
  rows.append(row)
 return rows,by
points=list(itertools.product(C['m_initial'],C['d_initial']))
# Additional refinement manifests use the same cache and same design scenarios.
for file in sorted(D.glob('refinement_*.json')):
 r=json.loads(file.read_text());points.extend((float(m),float(d)) for m,d in r['points'])
points=list(dict.fromkeys(points));rows,by=summarize(points,'evaluated')
for row in rows:
 row['stage']='initial_grid' if row['M'] in C['m_initial'] and row['D'] in C['d_initial'] else 'local_refinement'
fields=list(dict.fromkeys(k for x in rows for k in x))
with (D/'candidate_summary.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=fields,lineterminator='\n');w.writeheader();w.writerows(rows)
scenarios=[]
for m,d in points:
 for s in ids:
  x=read(s,m,d) or read(s,m,d,True)
  if x:
   row={'scenario':s,'M':m,'D':d,'status':x['status'],'objective':x.get('objective'),'elapsed_s':x.get('elapsed_s'),'failed_checks':'|'.join(k for k,v in x.get('checks',x.get('initial_checks',{})).items() if not v)}
   row.update(x.get('metrics',{}))
   wave=D/'cases'/f'{s}_M{m:g}_D{d:g}.npz'
   if wave.exists():
    data=np.load(wave)['signals'];mask=data[:,0]>=data[-1,0]-.1
    row['pcc_last_100ms_mean_W']=float(np.mean(data[mask,6]));row['p_ref_eff_last_100ms_mean_W']=float(np.mean(data[mask,15]))
   scenarios.append(row)
fields=list(dict.fromkeys(k for x in scenarios for k in x))
with (D/'scenario_metrics.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=fields,lineterminator='\n');w.writeheader();w.writerows(scenarios)
weights={'equal':[1/6]*6,'frequency_emphasis':[.5,.1,.1,.1,.1,.1],'voltage_emphasis':[.1,.1,.3,.3,.1,.1],'energy_emphasis':[.1,.1,.1,.1,.1,.5]}
sensitivity=[]
for name,w in weights.items():
 if not by:continue
 scored=sorted((float(max(mat@np.asarray(w))),m,d) for (m,d),mat in by.items())
 sensitivity.append({'weights':name,'vector':w,'best_M':scored[0][1],'best_D':scored[0][2],'worst_weighted_objective':scored[0][0]})
vec={k:np.max(v,axis=0) for k,v in by.items()};pareto=[]
for k,v in vec.items():
 if not any(np.all(w<=v) and np.any(w<v) for j,w in vec.items() if j!=k):pareto.append({'M':k[0],'D':k[1],'max_by_metric':dict(zip(K,v.tolist()))})
(D/'pareto_and_weights.json').write_text(json.dumps({'pareto_definition':'Non-dominated component-wise maxima across design scenarios, among evaluated feasible points only','pareto':pareto,'weight_sensitivity':sensitivity},indent=2)+'\n')
grid=np.full((3,3),np.nan)
for row in rows:
 if row['M'] in C['m_initial'] and row['D'] in C['d_initial']:
  i=C['m_initial'].index(row['M']);j=C['d_initial'].index(row['D']);grid[i,j]={'PENDING':0,'BLOCKED_INITIAL':1,'BLOCKED_DYNAMIC':1,'INFEASIBLE':2,'INFEASIBLE_INITIAL':2,'FEASIBLE':3}[row['status']]
fig,ax=plt.subplots(figsize=(7,4));im=ax.imshow(grid,vmin=0,vmax=3,cmap='RdYlGn',aspect='auto');ax.set_xticks(range(3),C['d_initial']);ax.set_yticks(range(3),C['m_initial']);ax.set_xlabel('D');ax.set_ylabel('M')
for i in range(3):
 for j in range(3):ax.text(j,i,['PENDING','BLOCKED','FAIL','PASS'][int(grid[i,j])],ha='center',va='center',fontsize=8)
fig.tight_layout();fig.savefig(D/'feasibility_map.svg');p=D/'feasibility_map.svg';p.write_text('\n'.join(x.rstrip() for x in p.read_text().splitlines())+'\n')
print(json.dumps({'candidate_summary':rows,'weights':sensitivity,'pareto':pareto},indent=2))
# Normalized signed slack for reporting; positive is inside the design bound.
bounds=C['bounds'];active=[]
for m,d in points:
 for s in ids:
  case=read(s,m,d)
  if not case or 'metrics' not in case:continue
  z=case['metrics'];v0=case['pre_vdc_V'];q=case['scenario']['qeff_Ah']/66
  slack={'vdc_min':(z['vdc_min_V']-bounds['vdc_min_V'])/bounds['vdc_min_V'],'vdc_max':(bounds['vdc_max_V']-z['vdc_max_V'])/bounds['vdc_max_V'],'vdc_excursion':1-z['vdc_excursion_V']/(.05*v0),'vac_min':(z['vac_min_V']-bounds['vac_min_V'])/bounds['vac_min_V'],'vac_max':(bounds['vac_max_V']-z['vac_max_V'])/bounds['vac_max_V'],'pack_current':1-z['pack_current_abs_A']/10,'bus_current':1-z['bus_current_abs_A']/20,'bus_power':1-z['bus_power_abs_W']/5000,'vpack_min':(z['vpack_min_V']-240)/240,'vpack_max':(398.4-z['vpack_max_V'])/398.4,'soc_min':z['soc_min']-.1,'soc_max':.9-z['soc_max'],'soh':q-.5,'modulation':1-z['modulation_max']/.95,'frequency_drop':1-z['frequency_drop_Hz']/.5,'recovery':-1 if z['recovery_s'] is None else 1-z['recovery_s']/5,'converter_no_saturation':1.0 if z['saturation_fraction']==0 else -1.0}
  for name,margin in sorted(slack.items(),key=lambda x:x[1]):active.append({'scenario':s,'M':m,'D':d,'constraint':name,'normalized_slack':margin,'status':case['status']})
with (D/'constraint_slacks.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=['scenario','M','D','constraint','normalized_slack','status'],lineterminator='\n');w.writeheader();w.writerows(active)

valid=[r for r in rows if r['status']=='FEASIBLE']
if valid:
 fig,ax=plt.subplots(figsize=(7,4)); vals=[r['objective'] for r in valid];ax.scatter(range(1,len(vals)+1),vals,label='candidato factible');ax.step(range(1,len(vals)+1),np.minimum.accumulate(vals),where='post',label='mejor acumulado');ax.set_xlabel('Orden de puntos en protocolo');ax.set_ylabel('Objetivo minimax');ax.grid(alpha=.3);ax.legend();fig.tight_layout();fig.savefig(D/'search_evolution.svg'); p=D/'search_evolution.svg';p.write_text('\n'.join(x.rstrip() for x in p.read_text().splitlines())+'\n')
# Plot candidate statuses across both original and extended domains.
fig,ax=plt.subplots(figsize=(7,4.5))
for status,color in [('FEASIBLE','#16835c'),('INFEASIBLE','#c64b42'),('INFEASIBLE_INITIAL','#c64b42'),('BLOCKED_INITIAL','#b98012'),('BLOCKED_DYNAMIC','#b98012'),('PENDING','#8c8c8c')]:
 group=[r for r in rows if r['status']==status]
 if group:ax.scatter([r['D'] for r in group],[r['M'] for r in group],c=color,label=status,s=70)
ax.set_xlabel('D [W·s/rad]');ax.set_ylabel('M [W·s²/rad]');ax.grid(alpha=.3);ax.legend(fontsize=8);fig.tight_layout();fig.savefig(D/'evaluated_domain.svg');p=D/'evaluated_domain.svg';p.write_text('\n'.join(x.rstrip() for x in p.read_text().splitlines())+'\n')
# Visual projection; Pareto status is computed in all six dimensions above.
if vec:
 frontier={(r['M'],r['D']) for r in pareto};fig,ax=plt.subplots(figsize=(7,4.5))
 for point,v in vec.items():
  ax.scatter(v[1],v[5],c='#b74b34' if point in frontier else '#777777');ax.annotate(f'{point[0]:g},{point[1]:g}',(v[1],v[5]),fontsize=7)
 ax.set_xlabel('Peor RoCoF normalizado');ax.set_ylabel('Peor energía total normalizada');ax.set_title('Proyección de Pareto (selección en seis dimensiones)');ax.grid(alpha=.3);fig.tight_layout();fig.savefig(D/'pareto_projection.svg');p=D/'pareto_projection.svg';p.write_text('\n'.join(x.rstrip() for x in p.read_text().splitlines())+'\n')
