"""BAT26-56 Stage 2C: Unit tests for operational coupling with BLAST-Lite 1.1.0."""
import sys
from pathlib import Path
import unittest

SRC = Path(__file__).resolve().parents[1]
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from bess.aging_capacity import CapacitySnapshot
from bess.model import SecondLifeBattery1RC
from bess.quasistatic_blast_coupling import run_coupled_blast_campaign


class Bat2656BlastCouplingTests(unittest.TestCase):
    def test_2day_coupled_vs_constant_and_separate_efc_counters(self):
        # 48h synthetic solar/load cycle at 25 C
        ghi = [0.0]*6 + [200.0, 500.0, 800.0, 950.0, 1000.0, 950.0, 800.0, 500.0, 200.0] + [0.0]*9
        ghi = ghi * 2
        tamb = [25.0] * 48
        load = [600.0]*6 + [1200.0]*10 + [1500.0]*5 + [800.0]*3
        load = load * 2

        rows_deg, sum_deg = run_coupled_blast_campaign(
            days=2, ghi_hourly_w_m2=ghi, t_amb_hourly_c=tamb,
            p_load_hourly_w=load, t_bess_hourly_c=tamb,
            soc_res=0.15, dt_s=300.0, degradable=True,
        )
        rows_con, sum_con = run_coupled_blast_campaign(
            days=2, ghi_hourly_w_m2=ghi, t_amb_hourly_c=tamb,
            p_load_hourly_w=load, t_bess_hourly_c=tamb,
            soc_res=0.15, dt_s=300.0, degradable=False,
        )

        # Energy & voltage invariants
        self.assertAlmostEqual(sum_deg["dc_balance_residual_kwh"], 0.0, places=10)
        self.assertAlmostEqual(sum_deg["ac_balance_residual_kwh"], 0.0, places=10)
        self.assertEqual(sum_deg["voltage_envelope_violations"], 0)
        self.assertEqual(sum_con["voltage_envelope_violations"], 0)

        # Day 1 uses 44.1 Ah; Day 2 in degradable mode uses reduced Q_eff < 44.1 Ah
        self.assertEqual(rows_deg[0]["q_eff_day_ah"], 44.1)
        self.assertLess(rows_deg[1]["q_eff_day_ah"], 44.1)
        self.assertEqual(rows_con[1]["q_eff_day_ah"], 44.1)

        # Monotone BLAST-Lite internal state across days (no reset)
        self.assertLess(rows_deg[1]["q_blast"], rows_deg[0]["q_blast"])
        self.assertGreater(rows_deg[1]["qLoss_t"], rows_deg[0]["qLoss_t"])
        self.assertGreater(rows_deg[1]["efc_blast_internal"], rows_deg[0]["efc_blast_internal"])

        # Separate EFC counters: efc_eff > efc_ini_44_1ah > efc_nom_66ah when Q_eff < 44.1 Ah
        self.assertGreater(sum_deg["efc_eff"], sum_deg["efc_ini_44_1ah"])
        self.assertGreater(sum_deg["efc_ini_44_1ah"], sum_deg["efc_nom_66ah"])
        self.assertAlmostEqual(
            sum_deg["efc_nom_66ah"] / sum_deg["efc_ini_44_1ah"], 44.1 / 66.0, places=12
        )

        # Verify linear z_deg does not double-count over CapacitySnapshot
        snap = CapacitySnapshot(66.0, 44.1, rows_deg[1]["q_blast"])
        bess = SecondLifeBattery1RC(
            r0_nominal_ohm=0.000970, q_nom_ref_ah=66.0, q_init_case_ah=44.1,
            r0_soh_sensitivity=1.0, k_deg=1.478e-6, soh_min=0.50,
        )
        r_a = bess.rhs(0.0, [0.5, 0.0, 0.0], 5.0, snap.soh, capacity_snapshot=snap)
        r_b = bess.rhs(0.0, [0.5, 0.0, 5000.0], 5.0, snap.soh, capacity_snapshot=snap)
        self.assertEqual(r_a[0], r_b[0])

    def test_pure_rest_calendar_only_and_coulombic_zero(self):
        # 48h pure rest: zero GHI, zero load -> zero current, calendar aging only
        ghi = [0.0] * 48
        tamb = [25.0] * 48
        load = [0.0] * 48

        rows, summ = run_coupled_blast_campaign(
            days=2, ghi_hourly_w_m2=ghi, t_amb_hourly_c=tamb,
            p_load_hourly_w=load, t_bess_hourly_c=tamb,
            soc_res=0.15, dt_s=300.0, window_hours=24, degradable=True, soc_init=0.60,
        )
        self.assertEqual(summ["throughput_abs_ah"], 0.0)
        self.assertEqual(summ["efc_eff"], 0.0)
        self.assertEqual(summ["efc_ini_44_1ah"], 0.0)
        self.assertEqual(summ["efc_nom_66ah"], 0.0)
        self.assertEqual(summ["efc_blast_internal"], 0.0)
        self.assertAlmostEqual(summ["soc_final"], 0.60, places=12)
        self.assertGreater(summ["qLoss_t_final"], 0.0)
        self.assertAlmostEqual(summ["qLoss_EFC_final"], 0.0, places=12)
        for r in rows:
            expected_shift = r["soc_end"] * (r["q_eff_after_ah"] - r["q_eff_day_ah"])
            self.assertAlmostEqual(r["charge_inventory_shift_ah"], expected_shift, places=12)

    def test_window_continuity_12h_24h_and_degradable_false_diagnostic(self):
        ghi = ([0.0]*6 + [200.0, 500.0, 800.0, 950.0, 1000.0, 950.0, 800.0, 500.0, 200.0] + [0.0]*9) * 2
        tamb = [28.0] * 48
        load = ([600.0]*6 + [1200.0]*10 + [1500.0]*5 + [800.0]*3) * 2

        rows_12, sum_12 = run_coupled_blast_campaign(
            days=2, ghi_hourly_w_m2=ghi, t_amb_hourly_c=tamb,
            p_load_hourly_w=load, t_bess_hourly_c=tamb,
            soc_res=0.15, dt_s=300.0, window_hours=12, degradable=True,
        )
        self.assertEqual(len(rows_12), 4)
        for i in range(len(rows_12) - 1):
            self.assertAlmostEqual(rows_12[i]["q_eff_after_ah"], rows_12[i+1]["q_eff_day_ah"], places=12)
        self.assertAlmostEqual(
            sum_12["cum_charge_inventory_shift_ah"],
            sum(r["charge_inventory_shift_ah"] for r in rows_12),
            places=12,
        )
        # No double counting at window boundaries: EFC_ini == throughput / (2 * 44.1)
        self.assertAlmostEqual(
            sum_12["efc_ini_44_1ah"], sum_12["throughput_abs_ah"] / (2.0 * 44.1), places=12
        )
        # 1RC R0 increases as SoH drops
        self.assertGreater(sum_12["r0_unit_1rc_final_ohm"], rows_12[0]["r0_unit_1rc_ohm"])

        # Constant-capacity mode: BLAST-Lite runs diagnostically, Q_eff & R0 stay fixed
        rows_con, sum_con = run_coupled_blast_campaign(
            days=2, ghi_hourly_w_m2=ghi, t_amb_hourly_c=tamb,
            p_load_hourly_w=load, t_bess_hourly_c=tamb,
            soc_res=0.15, dt_s=300.0, window_hours=24, degradable=False,
        )
        self.assertEqual(sum_con["q_eff_final_ah"], 44.1)
        self.assertEqual(sum_con["cum_charge_inventory_shift_ah"], 0.0)
        self.assertEqual(sum_con["r0_unit_1rc_final_ohm"], rows_con[0]["r0_unit_1rc_ohm"])
        self.assertLess(rows_con[-1]["q_blast"], 1.0)

    def test_soh_min_stopping_criterion(self):
        ghi = ([0.0]*6 + [200.0, 500.0, 800.0, 950.0, 1000.0, 950.0, 800.0, 500.0, 200.0] + [0.0]*9) * 10
        tamb = [30.0] * 240
        load = ([600.0]*6 + [1200.0]*10 + [1500.0]*5 + [800.0]*3) * 10

        # Initial SoH is 44.1/66.0 = 0.6681818...; set soh_min = 0.6681 to trigger early stop
        rows, summ = run_coupled_blast_campaign(
            days=10, ghi_hourly_w_m2=ghi, t_amb_hourly_c=tamb,
            p_load_hourly_w=load, t_bess_hourly_c=tamb,
            soc_res=0.15, dt_s=300.0, window_hours=24, degradable=True, soh_min=0.6681,
        )
        self.assertTrue(summ["stopped_at_soh_min"])
        self.assertLess(summ["days_completed"], 10)
        self.assertEqual(summ["threshold_day"], summ["days_completed"])
        self.assertEqual(len(rows), summ["days_completed"])
        self.assertLessEqual(summ["soh_final_pct"], 66.81)

    def test_7day_exact_prefix_match_with_30day_run(self):
        ghi = ([0.0]*6 + [200.0, 500.0, 800.0, 950.0, 1000.0, 950.0, 800.0, 500.0, 200.0] + [0.0]*9) * 30
        tamb = [26.0] * 720
        load = ([600.0]*6 + [1200.0]*10 + [1500.0]*5 + [800.0]*3) * 30

        rows_7, _ = run_coupled_blast_campaign(
            days=7, ghi_hourly_w_m2=ghi, t_amb_hourly_c=tamb,
            p_load_hourly_w=load, t_bess_hourly_c=tamb,
            soc_res=0.15, dt_s=300.0, window_hours=24, degradable=True,
        )
        rows_30, _ = run_coupled_blast_campaign(
            days=30, ghi_hourly_w_m2=ghi, t_amb_hourly_c=tamb,
            p_load_hourly_w=load, t_bess_hourly_c=tamb,
            soc_res=0.15, dt_s=300.0, window_hours=24, degradable=True,
        )
        self.assertEqual(len(rows_7), 7)
        self.assertEqual(len(rows_30), 30)
        for d in range(7):
            for k in (
                "q_eff_after_ah", "soc_end", "throughput_abs_ah", "q_blast",
                "qLoss_t", "qLoss_EFC", "efc_eff", "e_supplied_kwh", "e_ens_kwh",
            ):
                self.assertEqual(rows_7[d][k], rows_30[d][k])


if __name__ == "__main__":
    unittest.main()

