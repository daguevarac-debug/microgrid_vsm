"""BAT26-56 Stage 1: Unit and regression tests for unambiguous EFC metrics in BAT26-45."""
import sys
from pathlib import Path
from types import SimpleNamespace
import unittest

import numpy as np

SRC = Path(__file__).resolve().parents[1]
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from bess.aging_capacity import CapacitySnapshot
from bess.model import SecondLifeBattery1RC

from validation.run_bat26_45_multicycle import (
    C_RATE,
    INITIAL_CASE_AH,
    NOMINAL_AH,
    _check_state,
    _record,
    compute_daily_2p_current_a,
    compute_efc_metrics,
    daily_profile,
)


def _mock_blast_state(*, q: float, efc: float, q_loss_t: float, q_loss_efc: float, q_new: float = 0.7):
    return SimpleNamespace(
        outputs={"q": [q], "qNew": [q_new]},
        stressors={"efc": [efc]},
        states={"qLoss_t": [q_loss_t], "qLoss_EFC": [q_loss_efc]},
    )


class Bat2656EfcMetricsTests(unittest.TestCase):
    def test_day1_mathematical_identities_and_units(self):
        # Day 1 at Q_eff = 44.1 Ah, |DeltaSoC| = 1.6 -> A_abs = 1.6 * 44.1 = 70.56 Ah
        t, soc, _ = daily_profile(1)
        dt = np.diff(t)
        active_mask = t[:-1] < 3.2 * 3600.0
        # Integrate |i(t)| dt / 3600 directly from the active 0.5C ramp
        i_abs = np.where(active_mask, compute_daily_2p_current_a(INITIAL_CASE_AH, C_RATE), 0.0)
        a_abs_ah = float(np.sum(i_abs * dt) / 3600.0)
        self.assertAlmostEqual(a_abs_ah, 1.6 * INITIAL_CASE_AH, places=12)
        self.assertAlmostEqual(a_abs_ah, 70.56, places=12)

        m = compute_efc_metrics(cycle=1, cumulative_ah=a_abs_ah, efc_blast=0.8)
        self.assertAlmostEqual(m["throughput_abs_ah"], 70.56, places=12)
        self.assertAlmostEqual(m["efc_eff"], 0.8, places=12)
        self.assertAlmostEqual(m["efc_ini_44_1ah"], 0.8, places=12)
        self.assertAlmostEqual(m["efc_nom_66ah"], 70.56 / (2.0 * 66.0), places=12)
        self.assertAlmostEqual(m["efc_nom_66ah"], 0.5345454545454545, places=12)
        self.assertAlmostEqual(m["efc_blast_internal"], 0.8, places=12)

        # Exact ratio identity between 66 Ah nominal EFC and 44.1 Ah initial EFC
        self.assertAlmostEqual(
            m["efc_nom_66ah"] / m["efc_ini_44_1ah"],
            INITIAL_CASE_AH / NOMINAL_AH,
            places=12,
        )

    def test_1000_day_reference_full_precision_and_backward_compatibility(self):
        # Exact full-precision reference from real BLAST-Lite 1.1.0 1000-day execution:
        q_1000_cycling = 0.8130112539863016
        q_1000_calendar = 0.9042807906297966
        efc_blast_1000 = 711.4518428123408
        a_abs_1000 = 62750.05253604861

        cycling = _mock_blast_state(
            q=q_1000_cycling,
            efc=efc_blast_1000,
            q_loss_t=0.09582001192843252,
            q_loss_efc=0.09116873408526595,
        )
        calendar = _mock_blast_state(
            q=q_1000_calendar,
            efc=0.0,
            q_loss_t=0.09582001192843252,
            q_loss_efc=0.0,
        )
        row = _record(
            1000,
            cycling,
            calendar,
            q0_cycling=1.0,
            q0_calendar=1.0,
            cumulative_ah=a_abs_1000,
        )

        # Verify unambiguous indicators at 1000 days (full precision)
        self.assertAlmostEqual(row["efc_eff"], 800.0, places=12)
        self.assertAlmostEqual(row["efc_ini_44_1ah"], 711.4518428123425, places=12)
        self.assertAlmostEqual(row["efc_blast_internal"], 711.4518428123408, places=12)
        self.assertAlmostEqual(row["throughput_abs_ah"], 62750.05253604861, places=10)
        self.assertAlmostEqual(row["efc_nom_66ah"], 475.3791858791562, places=12)

        # Verify legacy fields remain intact and consistent
        self.assertEqual(row["nominal_efc_from_soc"], row["efc_eff"])
        self.assertEqual(row["efc_from_case_throughput"], row["efc_ini_44_1ah"])
        self.assertEqual(row["synthetic_throughput_ah"], row["throughput_abs_ah"])
        self.assertEqual(row["efc_blast"], row["efc_blast_internal"])

        # Regression invariance: SoH and Q_eff trajectories are untouched
        self.assertAlmostEqual(row["soh_cycling_pct"], 54.3239337890847, places=12)
        self.assertAlmostEqual(row["qeff_cycling_ah"], 35.8537963007959, places=12)
        self.assertAlmostEqual(row["soh_calendar_pct"], 60.422398282990954, places=12)
        self.assertAlmostEqual(row["qeff_calendar_ah"], 39.87878286677403, places=12)

    def test_calendar_zero_current_has_zero_throughput_and_efc(self):
        cycling = _mock_blast_state(q=0.95, efc=0.0, q_loss_t=0.05, q_loss_efc=0.0)
        calendar = _mock_blast_state(q=0.95, efc=0.0, q_loss_t=0.05, q_loss_efc=0.0)
        row = _record(
            0,
            cycling,
            calendar,
            q0_cycling=1.0,
            q0_calendar=1.0,
            cumulative_ah=0.0,
        )
        self.assertEqual(row["throughput_abs_ah"], 0.0)
        self.assertEqual(row["efc_eff"], 0.0)
        self.assertEqual(row["efc_ini_44_1ah"], 0.0)
        self.assertEqual(row["efc_nom_66ah"], 0.0)
        self.assertEqual(row["efc_blast_internal"], 0.0)
        self.assertEqual(row["cycle_loss_rest"], 0.0)
        _check_state(row, row)

    def test_no_double_counting_between_blast_snapshot_and_z_deg(self):
        self.assertIsNotNone(SecondLifeBattery1RC)
        snap = CapacitySnapshot(NOMINAL_AH, INITIAL_CASE_AH, 0.81301125)
        bess = SecondLifeBattery1RC(
            r0_nominal_ohm=0.000970,
            q_nom_ref_ah=NOMINAL_AH,
            q_init_case_ah=INITIAL_CASE_AH,
            r0_soh_sensitivity=1.0,
            k_deg=1.478e-6,
            soh_min=0.50,
        )
        rhs_low_z = bess.rhs(0.0, [0.5, 0.0, 0.0], 10.0, snap.soh, capacity_snapshot=snap)
        rhs_high_z = bess.rhs(0.0, [0.5, 0.0, 62750.07], 10.0, snap.soh, capacity_snapshot=snap)
        # Advancing diagnostic z_deg must NOT alter dSoC/dt when capacity_snapshot is active
        self.assertEqual(rhs_low_z[0], rhs_high_z[0])
        self.assertAlmostEqual(rhs_high_z[0], -10.0 / (3600.0 * snap.q_eff_ah), places=15)
        # Contrast with linear mode (capacity_snapshot=None): z_deg DOES alter dSoC/dt
        rhs_linear_low = bess.rhs(0.0, [0.5, 0.0, 0.0], 10.0, snap.soh, capacity_snapshot=None)
        rhs_linear_high = bess.rhs(0.0, [0.5, 0.0, 62750.07], 10.0, snap.soh, capacity_snapshot=None)
        self.assertNotEqual(rhs_linear_low[0], rhs_linear_high[0])

    def test_initial_0_5c_current_exceeds_pack_bus_10a_limit(self):
        i_2p_day1 = compute_daily_2p_current_a(INITIAL_CASE_AH, C_RATE)
        self.assertAlmostEqual(i_2p_day1, 22.05, places=12)
        self.assertGreater(i_2p_day1, 10.0)


if __name__ == "__main__":
    unittest.main()
