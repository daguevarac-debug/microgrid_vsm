import unittest
import numpy as np
from validation.bat26_pcc_pilot import Augmented, PROTOCOL, initialize
from validation.bat26_vsg_verification import model_for

class PccControlTests(unittest.TestCase):
    def test_initial_orbit_and_modulation(self):
        m,x,record=initialize(PROTOCOL['scenarios'][0],'pi')
        self.assertTrue(record['success']);self.assertLess(record['closure'],1e-6)
        m.rhs(0,x);self.assertLessEqual(m.controller.last_applied, .95*x[0]/(2*np.sqrt(2)))
    def test_antiwindup_uses_applied_amplitude(self):
        m,x,_=initialize(PROTOCOL['scenarios'][0],'pi')
        x[15]=30.
        m.rhs(0,x)
        self.assertGreater(m.controller.last_raw,m.controller.last_applied)
        self.assertLess(m.controller.integrator_derivative,0.)
    def test_historical_default_untouched(self):
        m=model_for(PROTOCOL['scenarios'][0],126.400642,629.032697)
        self.assertEqual(type(m.controller).__name__,'GFMController')
        self.assertEqual(m.controller.modulator.v_ln_rms,110.)

if __name__=='__main__':unittest.main()
