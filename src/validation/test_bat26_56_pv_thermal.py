"""BAT26-56 Stage 2B.1: Unit tests for PV thermal formulation and historical preservation."""
import sys
from pathlib import Path
import unittest

import numpy as np

SRC = Path(__file__).resolve().parents[1]
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from pv_model import build_longi_500m_datasheet_consistent_array
from quasistatic_microgrid import build_default_pv_array


class Bat2656PvThermalTests(unittest.TestCase):
    def test_historical_model_preserved_at_stc_and_56_25c(self):
        pv_hist = build_default_pv_array("historical")
        # Historical bug at 56.25 C: effective Voc_10 ~ 321.25 V -> 0 A at 340 V
        self.assertAlmostEqual(pv_hist.ipv_from_vpv(340.0, 1000.0, 25.0), 14.212, places=2)
        self.assertEqual(pv_hist.ipv_from_vpv(340.0, 1000.0, 56.25), 0.0)

    def test_datasheet_consistent_stc_and_ns_54(self):
        pv = build_longi_500m_datasheet_consistent_array(modules_in_series=1, strings_in_parallel=1)
        self.assertEqual(pv.p.module.ns_cells, 54)
        v, i, p = pv.pv_curve(1000.0, 25.0, num=500)
        isc = float(pv.ipv_from_vpv(0.0, 1000.0, 25.0))
        pmax = float(np.max(p))
        vmp = float(v[int(np.argmax(p))])
        imp = float(i[int(np.argmax(p))])
        self.assertAlmostEqual(isc, 15.30, places=2)
        self.assertLess(abs(vmp - 34.17) / 34.17, 0.01)
        self.assertLess(abs(imp - 14.63) / 14.63, 0.01)
        self.assertAlmostEqual(pmax, 499.9071, delta=0.5)

    def test_datasheet_consistent_voc_isc_pmax_temperature_coefficients(self):
        pv10 = build_longi_500m_datasheet_consistent_array(modules_in_series=10, strings_in_parallel=1)
        # At 56.25 C, datasheet Voc_10 = 10 * (41.35 - 0.086835 * 31.25) = 386.3640625 V
        # Check current just below 386.3 V is > 0 and at 386.4 V is 0
        self.assertGreater(pv10.ipv_from_vpv(386.2, 1000.0, 56.25), 0.0)
        self.assertEqual(pv10.ipv_from_vpv(386.4, 1000.0, 56.25), 0.0)
        # Positive generation at 340 V under 1000 W/m2, 56.25 C
        i_340 = pv10.ipv_from_vpv(340.0, 1000.0, 56.25)
        self.assertGreater(i_340, 10.0)

        # Check gamma_Pmax around -0.25%/C (consistent with datasheet -0.240%/C)
        _, _, p25 = pv10.pv_curve(1000.0, 25.0, num=400)
        _, _, p56 = pv10.pv_curve(1000.0, 56.25, num=400)
        gamma_pct_per_c = ((float(np.max(p56)) / float(np.max(p25))) - 1.0) / 31.25 * 100.0
        self.assertAlmostEqual(gamma_pct_per_c, -0.254, delta=0.02)

    def test_implicit_residual_and_physical_bounds(self):
        pv = build_longi_500m_datasheet_consistent_array(modules_in_series=1, strings_in_parallel=1)
        m = pv.p.module
        for g in (200.0, 500.0, 800.0, 1000.0):
            for tc in (25.0, 45.0, 56.25, 65.0):
                iph = pv._photocurrent(g, tc)
                io = pv._sat_current(tc)
                a = m.n * m.ns_cells * pv._thermal_voltage(tc)
                isc_t = pv.ipv_from_vpv(0.0, g, tc)
                for v_mod in (0.0, 20.0, 30.0, 34.0):
                    i_val = pv.ipv_from_vpv(v_mod, g, tc)
                    self.assertGreaterEqual(i_val, 0.0)
                    self.assertLessEqual(i_val, isc_t + 1e-6)
                    if i_val > 0.0:
                        res = iph - io * (np.exp((v_mod + i_val * m.rs) / a) - 1.0) - (v_mod + i_val * m.rs) / m.rsh - i_val
                        self.assertLess(abs(res), 1e-7)


if __name__ == "__main__":
    unittest.main()
