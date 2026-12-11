import unittest
import numpy as np
from scipy.linalg import expm
from validation.bat26_vsg_verification import (
    FAST, PROTOCOL, bounds_margins, initial, measured_rows, model_for, physical_states,
    recovery_time, rotating_rhs, signals,
)
from validation.bat26_vsg_fast_floquet import nonlinear_period_map, transverse


class VerificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        s = PROTOCOL['scenarios'][-1]
        cls.model = model_for(s,*PROTOCOL['strategies']['sobol'])
        cls.x, _, _ = initial(cls.model,s)

    def test_frozen_protocol(self):
        self.assertEqual(PROTOCOL['strategies']['sobol'],[126.400642,629.032697])
        cases = [s for s in PROTOCOL['scenarios'] if s['id'].startswith('H')]
        self.assertEqual([(s['temperature_C'],s['irradiance_W_m2'],s['soc'],s['qeff_Ah'],s['load_post_W']) for s in cases],
                         [(65,1000,.6,34.485,3600),(45,800,.3,33,3600),
                          (25,1000,.6,44.1,4200),(65,800,.15,34.485,4200),(45,1000,.85,33,3600)])
        self.assertEqual(FAST.tolist(),list(range(12))+[13])

    def test_rotating_transform_full_model(self):
        u = self.x.copy()
        u[1] += .12  # also excites zero sequence
        u[13] -= .02
        u[11] += .05
        speed,t = 376.,.027
        y = physical_states(u,t,speed)
        du = rotating_rhs(self.model,speed)(t,u)
        eps = 1e-8
        difference = (physical_states(u+eps*du,t+eps,speed)
                      -physical_states(u-eps*du,t-eps,speed))/(2*eps)
        np.testing.assert_allclose(difference,self.model.system_dynamics(t,y),rtol=1e-7,atol=2e-6)
        np.testing.assert_allclose(measured_rows(self.model,[t],u[:,None])[0],
                                   signals(self.model,t,y),rtol=1e-10,atol=1e-9)
        frozen=rotating_rhs(self.model,speed,freeze=True)(t,u)
        self.assertEqual(frozen[12],0)
        self.assertEqual(frozen[14],0)
        self.assertEqual(frozen[13],du[13])
        self.assertNotEqual(frozen[13],0)

    def test_recovery_requires_contiguous_half_second(self):
        t=np.linspace(0,5.7,571)
        f=np.where((t>=5.01),60.,59.)
        self.assertIsNone(recovery_time(t,f))
        self.assertEqual(recovery_time(t,np.where(t>=5.,60.,59.)),5.)

    def test_only_known_phase_removed(self):
        matrix=np.diag([1.,.9999998,1.00001])
        np.testing.assert_allclose(sorted(transverse(matrix,np.array([1.,0.,0.]))),[.9999998,1.00001])

    def test_exact_linear_period_map(self):
        a=np.array([[0.,0.],[1.,-7.]])
        q=np.array([.4,-.7])
        np.testing.assert_allclose(nonlinear_period_map(lambda u:a@u,a,.02,5)(q),expm(.02*a)@q)

    def test_dense_voltage_finds_intersample_violation(self):
        from types import SimpleNamespace
        from validation.bat26_vsg_verification import dense_ac
        m = SimpleNamespace(lcl=SimpleNamespace(L2=1.,R2=0.),
                            _load_at_time=lambda t:SimpleNamespace(l_h=1.,r_ohm=0.))
        def interpolated(t):
            y = np.zeros((15,) + np.shape(t))
            y[4:7] = 2*(105. - 2*np.exp(-((t-.00027)/.00008)**2))
            return y
        sol = SimpleNamespace(sol=interpolated)
        fine = dense_ac(sol,m,.00005,.001)
        self.assertGreater(np.min(interpolated(np.array([0.,.0005,.001]))[4]/2),104.5)
        self.assertAlmostEqual(fine['min']['value_V'],103.,places=6)
        self.assertAlmostEqual(fine['min']['time_s'],.00027,places=9)

    def test_retirement_threshold_is_inclusive(self):
        row=signals(self.model,0,self.x)[None,:]
        self.assertEqual(bounds_margins(row)['soh_low'],0)
        row[:,10]=.49999
        self.assertLess(bounds_margins(row)['soh_low'],0)


if __name__=='__main__':
    unittest.main()
