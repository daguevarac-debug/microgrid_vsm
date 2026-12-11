import unittest
import numpy as np
from microgrid import BalancedRLLoad
from validation.bat26_ac_parallel_diagnosis import branches

class ParallelTests(unittest.TestCase):
    def test_equal_rl_aggregate_and_energy(self):
        base=BalancedRLLoad.from_active_power(3000,.95)
        for power in (600,1200):
            extra=BalancedRLLoad.from_active_power(power,.95)
            eq=BalancedRLLoad.from_active_power(3000+power,.95)
            np.testing.assert_allclose(base.r_ohm/base.l_h,extra.r_ohm/extra.l_h)
            t=np.linspace(0,.02,2001)
            total=np.array([np.sin(377*t),np.sin(377*t-2*np.pi/3),np.sin(377*t+2*np.pi/3)])
            ib,ie=branches(total,total[:,0],t,base,extra)
            np.testing.assert_allclose(ib+ie,total,atol=1e-14)
            np.testing.assert_allclose(ib[:,0],total[:,0],atol=1e-14)
            np.testing.assert_allclose(ie[:,0],0,atol=1e-14)
            internal=.5*base.l_h*np.sum(ib**2,axis=0)+.5*extra.l_h*np.sum(ie**2,axis=0)-.5*eq.l_h*np.sum(total**2,axis=0)
            np.testing.assert_allclose(internal,internal[0]*np.exp(-2*base.r_ohm/base.l_h*t),atol=1e-14)
            np.testing.assert_allclose(internal[0],.5*(base.l_h-eq.l_h)*np.dot(total[:,0],total[:,0]),atol=1e-14)

if __name__=='__main__': unittest.main()
