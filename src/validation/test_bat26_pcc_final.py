import unittest
import numpy as np
from validation.bat26_pcc_final import PROTOCOL, SCENARIOS
from validation.bat26_vsg_verification import physical_states
from validation.bat26_pcc_pilot import GAINS

class ProtocolTests(unittest.TestCase):
    def test_frozen_values_and_cases(self):
        self.assertEqual(PROTOCOL['M'],126.400642)
        self.assertEqual(PROTOCOL['D'],629.032697)
        self.assertEqual(GAINS,{'feedforward_ohm':.334,'kp':.1,'ki':1.,'kaw':20.})
        self.assertEqual([s['id'] for s in SCENARIOS],['H1','H2','H3','H4','H5','J1','J2','J3','J4'])
        self.assertEqual([s['phase_deg'] for s in PROTOCOL['scenarios']],[30,75,120,15])
    def test_antiwindup_saturation_then_recovery(self):
        from validation.bat26_pcc_antiwindup import run
        data=run(20.)
        self.assertGreater(data[0,3],data[0,4])
        self.assertLess(data[400,2],data[0,2])
        self.assertAlmostEqual(data[401,3],data[401,4])
        self.assertGreater(data[-1,2],data[401,2])

    def test_rotation_preserves_currents_and_angle(self):
        x=np.zeros(16);x[1:4]=[2,-1,-1];x[4:7]=[3,4,-7];x[7:10]=[1,2,-3]
        y=physical_states(x,1.,2*np.pi/3)
        self.assertAlmostEqual(y[11],2*np.pi/3)
        for k in (1,4,7):self.assertAlmostEqual(np.linalg.norm(y[k:k+3]),np.linalg.norm(x[k:k+3]))
        self.assertEqual(y[15],0.)

if __name__=='__main__':unittest.main()
