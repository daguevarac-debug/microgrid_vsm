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


if __name__ == "__main__":
    unittest.main()
