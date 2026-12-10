"""Original BOA moves, constrained handling, deterministic synthetic benchmarks."""
import unittest
import numpy as np
from validation import bat26_vsg_boa as b

class BOATests(unittest.TestCase):
 def test_original_global_local_equations(self):
  x=np.array([.2,.7]);g=np.array([.8,.5]);j=np.array([.9,.1]);k=np.array([.3,.2]);r=.5;f=.01
  np.testing.assert_allclose(b.global_move(x,g,r,f),x+f*(r*r*g-x));np.testing.assert_allclose(b.local_move(x,j,k,r,f),x+f*(r*r*j-k))
 def test_intensity_and_unknown_never_replaces_feasible(self):
  self.assertGreater(b.fragrance(.1,.01,.1),b.fragrance(1,.01,.1));parent={'feasible':True,'objective':.3}
  self.assertIs(b.select_parent(parent,{'feasible':False,'objective':None,'status':'BLOCKED'}),parent)
  self.assertIs(b.select_parent(parent,{'feasible':False,'objective':.1,'status':'INFEASIBLE'}),parent)
  with self.assertRaises(ValueError):b.fragrance(None,.01,.1)
 def test_historical_maximin_population(self):
  p=b.farthest_initial(b.cbo.history());self.assertEqual([(r['M'],r['D']) for r in p],[(2,200),(120,2000),(20,1500),(80,200)])
 def test_seed_budget_and_clipping(self):
  p=b.farthest_initial(b.cbo.history());a=b.plan_generation(p,np.random.default_rng(2626),0);c=b.plan_generation(p,np.random.default_rng(2626),0)
  self.assertEqual(a,c);self.assertEqual(b.P['population']*b.P['iterations'],8);self.assertEqual(b.P['new_scenario_simulation_cap'],32)
  for x in a:self.assertTrue(np.all((np.array(x['normalized_proposed'])>=0)&(np.array(x['normalized_proposed'])<=1)))
 def test_sphere_and_rastrigin_are_greedy_benchmark_runs(self):
  def execute(fun):
   points=np.array([[.1,.1],[.3,.2],[.7,.6],[.9,.8]]);pop=[{'M':b.denormalize(x)[0],'D':b.denormalize(x)[1],'objective':fun(x),'feasible':True} for x in points];initial=min(p['objective'] for p in pop);rng=np.random.default_rng(19)
   for t in range(20):
    plan=b.plan_generation(pop,rng,t%2);new=[]
    for parent,p in zip(pop,plan):
     child={'M':p['M'],'D':p['D'],'objective':fun(np.array(p['normalized_proposed'])),'feasible':True};new.append(b.select_parent(parent,child))
    self.assertLessEqual(min(x['objective'] for x in new),min(x['objective'] for x in pop));pop=new
   return initial,min(p['objective'] for p in pop)
  sphere=lambda x:float(np.dot(x,x));rastrigin=lambda x:float(20+np.sum((10.24*(x-.5))**2-10*np.cos(2*np.pi*10.24*(x-.5))))
  a,z=execute(sphere);self.assertLess(z,a)
  a,z=execute(rastrigin);self.assertLessEqual(z,a);self.assertGreaterEqual(z,-1e-10)
 def test_model_cache_provenance_and_historical_exact_reuse(self):
  manifest=b.audit_history();self.assertTrue(manifest['fingerprint']);cache=b.expected_cache(120.,2000.)
  self.assertTrue(all(x['kind']=='historical_audited' and x['existed_before_request'] for x in cache.values()))
if __name__=='__main__':unittest.main()
