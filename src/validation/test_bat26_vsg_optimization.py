"""Checks for candidate evaluation and protected physical limits."""
import json, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
import validation.run_bat26_vsg_optimization as opt

class OptimizationContractTests(unittest.TestCase):
 def setUp(self):
  self.c=json.loads(opt.DESIGN.read_text());self.s=self.c['scenarios'][0]
 def test_model_scenario_and_snapshot(self):
  s=self.c['scenarios'][2];m=opt.model_for(s,20,200);x,fit,res=opt.initial(m,s)
  self.assertTrue(fit.success);self.assertLess(res,1e-7);self.assertEqual(x[12],s['soc']);self.assertAlmostEqual(m._capacity_snapshot.soh,s['qeff_Ah']/66)
  self.assertEqual(m.controller.p_ref,4000);self.assertEqual(m.pv.thermal_mode,'datasheet_consistent')
 def test_short_successful_solve_does_not_pass_horizon(self):
  real=opt.solve_ivp;calls=0
  def shortened(*args,**kwargs):
   nonlocal calls
   calls+=1
   if calls==1:return real(*args,**kwargs)
   return SimpleNamespace(success=True,message='fake truncation',t=np.array([0.,.1]),t_events=[np.array([])],nfev=1)
  with patch.object(opt,'solve_ivp',side_effect=shortened):
   result,arr=opt.run(self.s,80,1500,self.c)
  self.assertEqual(result['status'],'BLOCKED_HORIZON');self.assertFalse(result['horizon_complete']);self.assertIsNone(arr)
 def test_parameter_grid_and_unseen_cases(self):
  self.assertEqual(self.c['m_initial'],[2,20,80]);self.assertEqual(self.c['d_initial'],[0,200,1500]);self.assertEqual(len(self.c['scenarios']),4)
  self.assertTrue(all(s['temperature_C']!=65 and s['qeff_Ah']/66>.5225 for s in self.c['scenarios']))
 def test_pref_effective_is_bounded_and_signed_exchange(self):
  m=opt.model_for(self.s,80,1500);x,_,_=opt.initial(m,self.s); row=opt.signals(m,0,x)
  self.assertLessEqual(row[14],4000);self.assertLess(row[6],0);self.assertLess(row[14],4000)
if __name__=='__main__':unittest.main()
