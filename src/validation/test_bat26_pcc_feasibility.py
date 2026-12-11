import unittest
import numpy as np
from validation.bat26_pcc_feasibility import phasor, solve_case, model_for, PROTOCOL

class FeasibilityTests(unittest.TestCase):
    def test_lcl_full_phasors(self):
        model=model_for(PROTOCOL['scenarios'][0],126.400642,629.032697)
        for p,v,dc in [(3000,113.1937681,337.0108674),(3600,113.9077002,339.1364515),(4200,114.6356449,341.3037553)]:
            result=phasor(model,p)
            self.assertAlmostEqual(result['bridge_rms_V'],v,places=6)
            self.assertAlmostEqual(result['vdc_required_V'],dc,places=6)
            self.assertAlmostEqual(result['pcc_W'],p,places=7)
    def test_low_irradiance_detects_insufficient_modulation(self):
        result=solve_case(PROTOCOL['scenarios'][3],4200)
        self.assertTrue(result['root_ok'])
        self.assertLess(result['modulation_margin_V'],0)
        self.assertFalse(result['physical_checks']['modulation'])
        self.assertFalse(result['electrical_initial_checks_pass'])
        self.assertLess(result['closure_max_scaled'],1e-7)

if __name__=='__main__':unittest.main()
