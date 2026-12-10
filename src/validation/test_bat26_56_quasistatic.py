"""BAT26-56 Stage 2B: Unit tests for quasi-static energy model and physical invariants."""
import sys
from pathlib import Path
import unittest

SRC = Path(__file__).resolve().parents[1]
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from quasistatic_microgrid import QuasiStaticConfig, simulate_quasistatic_series


class Bat2656QuasiStaticTests(unittest.TestCase):
    def test_energy_conservation_and_charge_balance(self):
        cfg = QuasiStaticConfig(soc_init=0.50)
        ghi = [0.0, 200.0, 800.0, 1000.0, 600.0, 0.0]
        tamb = [25.0] * 6
        load = [1500.0, 1800.0, 2000.0, 1200.0, 3000.0, 2500.0]
        rows, summary = simulate_quasistatic_series(
            ghi_series_w_m2=ghi,
            t_amb_series_c=tamb,
            p_load_series_w=load,
            dt_s=3600.0,
            cfg=cfg,
        )
        self.assertAlmostEqual(summary["dc_balance_residual_kwh"], 0.0, places=10)
        self.assertAlmostEqual(summary["ac_balance_residual_kwh"], 0.0, places=10)

        # Exact coulomb counting: sum(i_u * dt / 3600) == Q_eff * (SoC_0 - SoC_N)
        net_ah = sum(float(r["i_unit_a"]) for r in rows)
        expected_net_ah = cfg.q_eff_ah * (summary["soc_init"] - summary["soc_final"])
        self.assertAlmostEqual(net_ah, expected_net_ah, places=11)
        abs_ah = sum(abs(float(r["i_unit_a"])) for r in rows)
        self.assertAlmostEqual(abs_ah, summary["throughput_abs_ah"], places=12)

    def test_zero_irradiance_and_deficit_at_minimum_reserve(self):
        # Start exactly at soc_res = 0.15 with G = 0 -> discharge blocked, all load becomes ENS
        cfg = QuasiStaticConfig(soc_init=0.15, soc_res=0.15, soc_min=0.10)
        rows, summary = simulate_quasistatic_series(
            ghi_series_w_m2=[0.0, 0.0],
            t_amb_series_c=[26.0, 26.0],
            p_load_series_w=[2000.0, 2000.0],
            dt_s=3600.0,
            cfg=cfg,
        )
        for r in rows:
            self.assertEqual(r["p_pv_avail_w"], 0.0)
            self.assertEqual(r["i_unit_a"], 0.0)
            self.assertEqual(r["p_bus_w"], 0.0)
            self.assertEqual(r["soc_after"], 0.15)
            self.assertAlmostEqual(r["p_ens_w"], 2000.0, places=9)
        self.assertAlmostEqual(summary["e_ens_kwh"], 4.0, places=9)

    def test_pre_bounded_current_prevents_crossing_soc_reserve_without_clipping(self):
        # Small margin above soc_res: current must be pre-bounded so soc_after >= soc_res exactly
        cfg = QuasiStaticConfig(soc_init=0.16, soc_res=0.15, soc_min=0.10)
        rows, summary = simulate_quasistatic_series(
            ghi_series_w_m2=[0.0],
            t_amb_series_c=[25.0],
            p_load_series_w=[4200.0],
            dt_s=3600.0,
            cfg=cfg,
        )
        r = rows[0]
        self.assertGreater(r["i_unit_a"], 0.0)
        self.assertLessEqual(r["i_unit_a"], cfg.q_eff_ah * (0.16 - 0.15) + 1e-12)
        self.assertGreaterEqual(r["soc_after"], cfg.soc_res - 1e-12)
        self.assertGreater(r["p_ens_w"], 0.0)
        self.assertAlmostEqual(summary["ac_balance_residual_kwh"], 0.0, places=10)

    def test_pv_surplus_and_fully_charged_battery_curtailment(self):
        # At soc_max = 0.90 with high irradiance (T_cell=25C) and small load -> charge blocked, excess -> curtailment
        cfg = QuasiStaticConfig(soc_init=0.90, soc_max=0.90, noct_c=20.0)
        rows, summary = simulate_quasistatic_series(
            ghi_series_w_m2=[1000.0],
            t_amb_series_c=[25.0],
            p_load_series_w=[500.0],
            dt_s=3600.0,
            cfg=cfg,
        )
        r = rows[0]
        self.assertEqual(r["i_unit_a"], 0.0)
        self.assertEqual(r["p_bus_w"], 0.0)
        self.assertEqual(r["soc_after"], 0.90)
        self.assertGreater(r["p_curt_w"], 3000.0)
        self.assertAlmostEqual(r["p_ens_w"], 0.0, places=12)
        self.assertAlmostEqual(summary["dc_balance_residual_kwh"], 0.0, places=10)

    def test_converter_limits_and_single_efficiency_application(self):
        cfg = QuasiStaticConfig(soc_init=0.50, noct_c=20.0)
        # Step 0: large surplus (charge at T_cell=25C), Step 1: large deficit (discharge)
        rows, _ = simulate_quasistatic_series(
            ghi_series_w_m2=[1000.0, 0.0],
            t_amb_series_c=[25.0, 25.0],
            p_load_series_w=[0.0, 4200.0],
            dt_s=3600.0,
            cfg=cfg,
        )
        chg, dis = rows[0], rows[1]
        self.assertLess(chg["i_unit_a"], 0.0)
        self.assertAlmostEqual(chg["p_bank_w"], cfg.eta_charge * chg["p_bus_w"], places=9)
        self.assertGreater(dis["i_unit_a"], 0.0)
        self.assertAlmostEqual(dis["p_bus_w"], cfg.eta_discharge * dis["p_bank_w"], places=9)
        for r in rows:
            self.assertLessEqual(abs(r["i_unit_a"]), cfg.unit_discharge_max_a + 1e-12)
            self.assertLessEqual(abs(r["i_bus_a"]), cfg.bus_current_max_a + 1e-12)
            self.assertLessEqual(abs(r["p_bus_w"]), cfg.bus_power_max_w + 1e-9)
            self.assertGreaterEqual(r["v_unit_v"], 2.50 - 1e-9)
            self.assertLessEqual(r["v_unit_v"], 4.15 + 1e-9)
            self.assertGreaterEqual(r["v_unit_end_v"], 2.50 - 1e-9)
            self.assertLessEqual(r["v_unit_end_v"], 4.15 + 1e-9)

    def test_end_of_interval_voltage_and_parallel_strings(self):
        cfg1 = QuasiStaticConfig(soc_init=0.50, pv_strings_parallel=1)
        cfg2 = QuasiStaticConfig(soc_init=0.50, pv_strings_parallel=2)
        r1, s1 = simulate_quasistatic_series(
            ghi_series_w_m2=[800.0, 0.0],
            t_amb_series_c=[28.0, 25.0],
            p_load_series_w=[2000.0, 2000.0],
            dt_s=3600.0,
            cfg=cfg1,
        )
        r2, s2 = simulate_quasistatic_series(
            ghi_series_w_m2=[800.0, 0.0],
            t_amb_series_c=[28.0, 25.0],
            p_load_series_w=[2000.0, 2000.0],
            dt_s=3600.0,
            cfg=cfg2,
        )
        self.assertAlmostEqual(r2[0]["p_pv_avail_w"], 2.0 * r1[0]["p_pv_avail_w"], places=9)
        self.assertEqual(s1["voltage_envelope_violations"], 0.0)
        self.assertEqual(s2["voltage_envelope_violations"], 0.0)


if __name__ == "__main__":
    unittest.main()
