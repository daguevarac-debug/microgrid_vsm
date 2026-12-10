"""CBO data and acquisition contracts without launching new plant simulations."""
import unittest
import numpy as np
from validation import bat26_vsg_cbo as c

class CBOTests(unittest.TestCase):
 def test_history_complete_and_blocked_not_invented(self):
  data=c.history();self.assertEqual(len(data),9);self.assertTrue(all(d['D']>0 and d['feasible'] for d in data));self.assertTrue(all(len(d['margins'])==5 for d in data))
 def test_incomplete_and_right_censored_are_not_observations(self):
  self.assertIsNone(c.aggregate([])); s={'horizon_complete':False,'objective':0.0,'metrics':{}}
  self.assertIsNone(c.aggregate([s]*4))
 def test_budget_and_reserved_scenarios(self):
  b=c.P['budget'];self.assertLessEqual(b['planned_cbo_pairs']+b['planned_sobol_pairs'],b['absolute_new_pair_cap']);self.assertLessEqual(b['absolute_new_pair_cap'],12)
  self.assertEqual([s['id'] for s in c.CONF['scenarios']],['S1','S2','S3','S4']);self.assertEqual(c.CONF['horizon_s'],5.7)
 def test_acquisition_reproducible_and_in_box(self):
  data=c.history();exclude=[(r['M'],r['D']) for r in data];a,_=c.propose(data,0,exclude);b,_=c.propose(data,0,exclude)
  self.assertAlmostEqual(a['M'],b['M']);self.assertAlmostEqual(a['D'],b['D']);self.assertTrue(2<=a['M']<=160);self.assertTrue(200<=a['D']<=2500)
  self.assertTrue(np.isfinite(a['log_acquisition']));self.assertTrue(0<=a['independence_feasibility_probability']<=1)
 def test_provenance_stable(self):
  a=c.provenance();b=c.provenance();self.assertEqual(a['fingerprint'],b['fingerprint']);self.assertIn('src/controllers/gfm_controller.py',a['files']);self.assertIn('src/config.py',a['files']);self.assertIn('scipy',a['versions'])
if __name__=='__main__':unittest.main()
