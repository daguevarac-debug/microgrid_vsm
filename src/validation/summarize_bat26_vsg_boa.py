"""Trace, accounting, comparison and figures for the constrained BOA campaign."""
import csv,json,sys
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
SRC=Path(__file__).resolve().parents[1];sys.path.insert(0,str(SRC))
from validation import bat26_vsg_cbo as c
from validation import bat26_vsg_boa as b
O=b.OUT

def write_csv(path,rows):
 fields=list(dict.fromkeys(k for row in rows for k in row))
 with path.open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields,lineterminator='\n');w.writeheader();w.writerows(rows)
def fig_save(fig,name):
 fig.tight_layout();fig.savefig(O/name);p=O/name;p.write_text('\n'.join(q.rstrip() for q in p.read_text().splitlines())+'\n');plt.close(fig)

def main():
 state=json.loads((O/'campaign.json').read_text());previous=json.loads((c.OUT/'campaign.json').read_text());base=min(x['objective'] for x in state['initial_population'] if x['feasible']);
 rows=[];scenarios=[];seen=set();counts={'initial_pairs_reused':4,'initial_scenario_results_reused':16,'proposal_pairs_requested':0,'proposal_pairs_new':0,'proposal_pairs_fully_cached':0,'scenario_requests':0,'scenario_runs_new':0,'scenario_results_reused':0};best=base
 gens=list(state['generations'])+([state['current']] if state['current'] else [])
 for gen in gens:
  for rr in gen['results']:
   p=rr['proposal'];a=rr['aggregate'];pair_new=False;counts['proposal_pairs_requested']+=1
   row={'iteration':gen['iteration'],'particle':p['particle'],'mode':p['mode'],'M':p['M'],'D':p['D'],'status':a['status'],'objective':a['objective'],'feasible':a['feasible'],'fragrance':p['fragrance'],'a':p['a'],'clipped':p['clipped'],'wall_s':rr['wall_s']}
   for sid,entry in rr['cache'].items():
    key=entry['key'];cached=bool(entry['existed_before_request'] or key in seen);seen.add(key);counts['scenario_requests']+=1;counts['scenario_results_reused' if cached else 'scenario_runs_new']+=1;pair_new|=not cached
    path=(c.ROOT/key) if entry['kind']=='historical_audited' else (c.OUT/'evaluations'/(key+'.json'));record=json.loads(path.read_text());z={'iteration':gen['iteration'],'particle':p['particle'],'scenario':sid,'M':p['M'],'D':p['D'],'status':record['status'],'objective':record.get('objective'),'cached':cached,'cache_key':key,'elapsed_s':record.get('elapsed_s'),'failed_checks':'|'.join(k for k,v in record.get('checks',record.get('initial_checks',{})).items() if not v),'pre_pcc_W':record.get('pre_pcc_W'),'pre_ref_eff_W':record.get('pre_ref_eff_W')};z.update(record.get('metrics',{}));scenarios.append(z)
   counts['proposal_pairs_new' if pair_new else 'proposal_pairs_fully_cached']+=1
   if a['feasible'] and a['objective'] is not None:best=min(best,a['objective'])
   row['pair_new']=pair_new;row['best_observed']=best;rows.append(row)
 write_csv(O/'evaluations.csv',rows)
 if scenarios:write_csv(O/'scenario_metrics.csv',scenarios)
 diversity=[{'iteration':x['iteration'],'before':x['diversity_before'],'after':x.get('diversity_after'),'best_after':x.get('best_after')} for x in gens]
 write_csv(O/'diversity.csv',diversity)
 methods={}
 for method in ('cbo','sobol'):
  inc=min(z['objective'] for z in previous['initial'] if z['feasible']);trace=[]
  for e in previous[method]:
   q=e.get('aggregate')
   if q and q['feasible']:inc=min(inc,q['objective'])
   trace.append(inc)
  methods[method]=trace
 methods['boa']=[r['best_observed'] for r in rows]
 comp=[]
 for i in range(1,max(len(v) for v in methods.values())+1):
  for method,vals in methods.items():
   if i<=len(vals):comp.append({'method':method,'new_pair_number':i,'best_feasible_including_common_history':vals[i-1]})
 write_csv(O/'comparison.csv',comp)
 incumbent=min((r for r in state['population'] if r['feasible']),key=lambda r:r['objective']);sobol=min((e['aggregate'] for e in previous['sobol'] if e.get('aggregate') and e['aggregate']['feasible']),key=lambda r:r['objective'])
 summary={'counts':counts,'initial_population':state['initial_population'],'best_BOA_population':incumbent,'previous_sobol_best':sobol,'comparison_first_four':{k:(v[3] if len(v)>=4 else None) for k,v in methods.items()},'diversity':diversity,'total_pair_wall_s':sum(r['wall_s'] for r in rows),'new_scenario_elapsed_sum_s':sum(z['elapsed_s'] for z in scenarios if not z['cached'] and z['elapsed_s'] is not None),'status':'COMPLETE' if len(state['generations'])==2 else 'IN_PROGRESS','comparison_caution':'BOA has four historical initial individuals; CBO/Sobol saw nine historical observations. One seed each; no statistical ranking.'}
 (O/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
 fig,ax=plt.subplots(figsize=(7,4));styles={'boa':'-o','cbo':'-s','sobol':'-^'}
 for m,v in methods.items():ax.step(range(len(v)+1),[base]+v,styles[m],where='post',label=m.upper())
 ax.set_xlabel('Pares solicitados después del historial');ax.set_ylabel('Mejor J factible observado');ax.set_title('Presupuesto y mejor valor observado');ax.grid(alpha=.3);ax.legend();fig_save(fig,'incumbent_comparison.svg')
 fig,ax=plt.subplots(figsize=(7,5));z=np.array([[r['M'],r['D']] for r in state['initial_population']]);ax.scatter(z[:,0],z[:,1],marker='s',label='población inicial',color='black')
 for it,col in [(1,'#1f77b4'),(2,'#c33a28')]:
  pts=[r for r in rows if r['iteration']==it]
  if pts:ax.scatter([r['M'] for r in pts],[r['D'] for r in pts],label=f'iteración {it}',color=col)
 ax.scatter([sobol['M']],[sobol['D']],marker='*',s=140,label='referencia Sobol posterior',color='#2ca02c');ax.set_xlim(2,160);ax.set_ylim(200,2500);ax.set_xlabel('M');ax.set_ylabel('D');ax.legend(fontsize=8);ax.grid(alpha=.3);fig_save(fig,'population_positions.svg')
 print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
