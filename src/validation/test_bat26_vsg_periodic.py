"""Physical contracts for the periodic initialization, not a stability claim."""
import unittest
import numpy as np
from validation.run_bat26_vsg_periodic import J, build, rootcase, frozen_rhs

class PeriodicInitializationTests(unittest.TestCase):
    def test_rotation_generator_matches_abc_sine(self):
        phase=.31; a=phase+np.array([0,-2*np.pi/3,2*np.pi/3])
        np.testing.assert_allclose(J@np.sin(a),np.cos(a),atol=1e-14)

    def test_frozen_slow_states_and_running_rc(self):
        m=build('historical',25); x=np.asarray(m.initial_state_with_bess()); x[0]=330.;x[13]=.1
        physical=np.asarray(m.system_dynamics(0,x)); frozen=frozen_rhs(m)(0,x)
        self.assertEqual(frozen[12],0.);self.assertEqual(frozen[14],0.)
        self.assertNotEqual(physical[12],0.); self.assertEqual(frozen[13],physical[13])
        np.testing.assert_allclose(frozen[:12],physical[:12])

    def test_solution_at_fixed_phase_is_rotating_equilibrium(self):
        m,x,sol,r=rootcase('datasheet_consistent',45)
        self.assertTrue(sol.success);self.assertLess(np.max(np.abs(r)),1e-7)
        self.assertEqual(x[11],0.);self.assertEqual(x[12],.6)
        self.assertAlmostEqual(m._capacity_snapshot.soh,44.1/66.)

if __name__=='__main__':unittest.main()
