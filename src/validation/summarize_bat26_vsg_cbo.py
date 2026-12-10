"""Make trace, uncertainty and feasibility surfaces from real CBO observations."""
from __future__ import annotations
import csv,json,sys
from pathlib import Path
import numpy as np
from scipy.special import ndtr
import torch
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
SRC=Path(__file__).resolve().parents[1];sys.path.insert(0,str(SRC))
from validation import bat26_vsg_cbo as cbo
O=cbo.OUT

def main():
 state=json.loads((O/'campaign.json').read_text());base=state['initial'];rows=[]; comparison=[]
 for method in ('cbo','sobol'):
  incumbent=min(r['objective'] for r in base if r['feasible'])
  for entry in state[method]:
   p=entry['proposal'];a=entry.get('aggregate');
   row={'method':method,'iteration':entry['iteration'],'M':p['M'],'D':p['D'],'status':entry['status'],'predicted_objective_mean':p.get('predicted_objective_mean'),'predicted_objective_std':p.get('predicted_objective_std'),'predicted_feasibility_independent':p.get('independence_feasibility_probability'),'log_acquisition':p.get('log_acquisition')}
   if a:
    row.update(actual_objective=a['objective'],actual_feasible=a['feasible'],**{f'margin_{k}':v for k,v in zip(cbo.NAMES,a['margins'])})
    if a['feasible']:incumbent=min(incumbent,a['objective'])
   row['best_observed']=incumbent;rows.append(row)
  comparison.append({'method':method,'initial_best':min(r['objective'] for r in base if r['feasible']),'completed':sum(e['status']=='COMPLETE' for e in state[method]),'best_observed':incumbent,'single_seed_caution':True})
 fields=list(dict.fromkeys(k for r in rows for k in r))
 with (O/'observations.csv').open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields,lineterminator='\n');w.writeheader();w.writerows(rows)
 (O/'method_comparison.json').write_text(json.dumps(comparison,indent=2)+'\n')
 case_rows=[]
 for method in ('cbo','sobol'):
  for e in state[method]:
   for key in e.get('scenario_cache_keys',[]):
    case=json.loads((O/'evaluations'/(key+'.json')).read_text());z={'method':method,'iteration':e['iteration'],'scenario':case['scenario']['id'],'M':case['M'],'D':case['D'],'status':case['status'],'cache_key':key,'objective':case.get('objective'),'elapsed_s':case.get('elapsed_s'),'failed_checks':'|'.join(k for k,v in case.get('checks',case.get('initial_checks',{})).items() if not v),'pre_pcc_W':case.get('pre_pcc_W'),'pre_ref_eff_W':case.get('pre_ref_eff_W')};z.update(case.get('metrics',{}));z.update({f'objective_{k}':v for k,v in case.get('objective_terms',{}).items()});case_rows.append(z)
 if case_rows:
  fields=list(dict.fromkeys(k for r in case_rows for k in r))
  with (O/'scenario_results.csv').open('w',newline='') as f:
   w=csv.DictWriter(f,fieldnames=fields,lineterminator='\n');w.writeheader();w.writerows(case_rows)
 fits=[];training=list(base)
 for entry in state['cbo']:
  model_i,offset_i,scale_i=cbo.fit_models(training)
  fits.append({'iteration':entry['iteration'],'training_pairs':len(training),'offset':offset_i.tolist(),'scale':scale_i.tolist(),'models':[{k:v.detach().cpu().numpy().tolist() for k,v in sub.state_dict().items()} for sub in model_i.models]})
  if entry.get('aggregate') is not None:training.append(entry['aggregate'])
 (O/'surrogate_fits.json').write_text(json.dumps(fits,indent=2)+'\n')
 data=training
 model,offset,scale=cbo.fit_models(data);gx=np.linspace(2,160,55);gy=np.linspace(200,2500,55);M,D=np.meshgrid(gx,gy);xy=np.column_stack([M.ravel(),D.ravel()]);u=(xy-cbo.LOWER)/(cbo.UPPER-cbo.LOWER)
 with torch.no_grad():
  post=model.posterior(torch.tensor(u));mu=post.mean.numpy()*scale+offset;sd=np.sqrt(np.maximum(post.variance.numpy(),1e-30))*scale;prob=np.prod(ndtr(mu[:,1:]/sd[:,1:]),axis=1)
 mat=np.column_stack((xy,-mu[:,0],sd[:,0],prob,mu[:,1:],sd[:,1:]));header=['M','D','objective_mean','objective_std','p_feasible_independent']+[f'{x}_mean' for x in cbo.NAMES]+[f'{x}_std' for x in cbo.NAMES]
 np.savetxt(O/'surrogate_grid.csv',mat,delimiter=',',header=','.join(header),comments='')
 fig,axs=plt.subplots(1,3,figsize=(15,4),constrained_layout=True)
 for ax,z,title in zip(axs,(-mu[:,0],sd[:,0],prob),('E[J] minimax GP','Desviación estándar GP','P(factibilidad) independiente')):
  h=ax.contourf(M,D,z.reshape(M.shape),levels=20);fig.colorbar(h,ax=ax);ax.scatter([r['M'] for r in base],[r['D'] for r in base],c='white',edgecolors='black',s=20,label='histórico')
  if state['cbo']:ax.scatter([e['proposal']['M'] for e in state['cbo']],[e['proposal']['D'] for e in state['cbo']],marker='x',c='red',s=35,label='CBO')
  ax.set_xlabel('M');ax.set_ylabel('D');ax.set_title(title)
 axs[0].legend(fontsize=7);fig.savefig(O/'surrogate_surfaces.svg');p=O/'surrogate_surfaces.svg';p.write_text('\n'.join(x.rstrip() for x in p.read_text().splitlines())+'\n');plt.close(fig)
 fig,ax=plt.subplots(figsize=(7,4));
 for method in ('cbo','sobol'):
  vals=[r['best_observed'] for r in rows if r['method']==method]; ax.step(range(len(vals)+1),[comparison[0]['initial_best']]+vals,where='post',marker='o',label=method)
 ax.set_xlabel('Nuevos pares evaluados');ax.set_ylabel('Mejor objetivo factible observado');ax.legend();ax.grid(alpha=.3);fig.tight_layout();fig.savefig(O/'best_evolution.svg');p=O/'best_evolution.svg';p.write_text('\n'.join(x.rstrip() for x in p.read_text().splitlines())+'\n');plt.close(fig)
 print(json.dumps(comparison,indent=2))
if __name__=='__main__':main()
