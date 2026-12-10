"""BAT26-56 Stage 2C: Operational coupling pilot (7d and 30d, P0-P5, constant vs degradable)."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from bess.aging_capacity import CapacitySnapshot
from bess.quasistatic_blast_coupling import run_coupled_blast_campaign
from validation.run_bat26_45_multicycle import _verify_original_blast, daily_profile
from validation.run_bat26_56_stage2b_pilot import (
    load_ieee_european_lv_profile,
    load_nasa_power_2023,
    select_7day_pilot_window,
)


def run_p0_synthetic(days: int) -> tuple[list[dict], dict]:
    Battery, _ = _verify_original_blast()
    model = Battery()
    q0 = float(model.outputs["q"][-1])
    rows = []
    throughput_ah = 0.0
    efc_eff = 0.0
    for d in range(1, days + 1):
        snap_before = CapacitySnapshot(66.0, 44.1, float(model.outputs["q"][-1]) / q0)
        t, soc, temp = daily_profile(d)
        model.update_battery_state(t, soc, temp)
        q_after = float(model.outputs["q"][-1])
        snap_after = CapacitySnapshot(66.0, 44.1, q_after / q0)
        throughput_ah += 1.6 * snap_before.q_eff_ah
        efc_eff += 0.8
        rows.append({
            "day": d,
            "q_eff_day_ah": snap_before.q_eff_ah,
            "q_eff_after_ah": snap_after.q_eff_ah,
            "soh_after_pct": snap_after.soh * 100.0,
            "q_blast": q_after,
            "qLoss_t": float(model.states["qLoss_t"][-1]),
            "qLoss_EFC": float(model.states["qLoss_EFC"][-1]),
            "t_bess_mean_c": 25.0,
            "throughput_abs_ah": throughput_ah,
            "efc_eff": efc_eff,
            "efc_ini_44_1ah": throughput_ah / (2.0 * 44.1),
            "efc_nom_66ah": throughput_ah / (2.0 * 66.0),
            "efc_blast_internal": float(model.stressors["efc"][-1]),
        })
    last = rows[-1]
    summary = {
        "days": days,
        "degradable": True,
        "soh_init_pct": (44.1 / 66.0) * 100.0,
        "soh_final_pct": last["soh_after_pct"],
        "delta_soh_pp": last["soh_after_pct"] - (44.1 / 66.0) * 100.0,
        "q_eff_final_ah": last["q_eff_after_ah"],
        "qLoss_t_final": last["qLoss_t"],
        "qLoss_EFC_final": last["qLoss_EFC"],
        "t_bess_mean_c": 25.0,
        "throughput_abs_ah": throughput_ah,
        "efc_eff": efc_eff,
        "efc_ini_44_1ah": last["efc_ini_44_1ah"],
        "efc_nom_66ah": last["efc_nom_66ah"],
        "efc_blast_internal": last["efc_blast_internal"],
    }
    return rows, summary


def _write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--nasa-json", type=Path, required=True)
    ap.add_argument("--ieee-lv-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    nasa = load_nasa_power_2023(args.nasa_json)
    load_prof = load_ieee_european_lv_profile(args.ieee_lv_dir)
    win = select_7day_pilot_window(nasa["ghi_w_m2"])
    h0 = win["start_day_idx"] * 24

    all_results = {"pilot_start_timestamp": nasa["timestamps"][h0], "dt_s": 300.0, "campaigns": {}}
    stored_30d_deg = {}

    for days in (7, 30):
        hrs = days * 24
        ghi = nasa["ghi_w_m2"][h0:h0 + hrs]
        tamb = nasa["t2m_c"][h0:h0 + hrs]
        load_a = [1500.0 * load_prof["norm_hourly"][h % 24] for h in range(hrs)]
        load_c = [3000.0 * load_prof["norm_hourly"][h % 24] for h in range(hrs)]

        # P0 synthetic
        p0_rows, p0_sum = run_p0_synthetic(days)
        all_results["campaigns"][f"{days}d_P0_synthetic_25C"] = p0_sum
        _write_csv(args.out_dir / f"stage2c_{days}d_P0_synthetic.csv", p0_rows)

        # P1..P5 (both degradable and constant capacity)
        specs = [
            ("P1_A_25C_res15", load_a, [25.0] * hrs, 0.15),
            ("P2_A_Tamb_res15", load_a, tamb, 0.15),
            ("P3_A_TambP5_res15", load_a, [t + 5.0 for t in tamb], 0.15),
            ("P4_A_Tamb_res10", load_a, tamb, 0.10),
            ("P5_C_Tamb_res15", load_c, tamb, 0.15),
        ]
        for label, p_load, t_bess, res in specs:
            for deg_flag, suffix in ((True, "deg"), (False, "const")):
                rows, summary = run_coupled_blast_campaign(
                    days=days,
                    ghi_hourly_w_m2=ghi,
                    t_amb_hourly_c=tamb,
                    p_load_hourly_w=p_load,
                    t_bess_hourly_c=t_bess,
                    soc_res=res,
                    dt_s=300.0,
                    degradable=deg_flag,
                )
                assert abs(summary["dc_balance_residual_kwh"]) < 1e-8
                assert abs(summary["ac_balance_residual_kwh"]) < 1e-8
                assert summary["voltage_envelope_violations"] == 0
                assert summary["max_abs_i_unit_a"] <= 10.0 + 1e-12
                key = f"{days}d_{label}_{suffix}"
                all_results["campaigns"][key] = summary
                _write_csv(args.out_dir / f"stage2c_{key}.csv", rows)
                if days == 30 and deg_flag:
                    stored_30d_deg[label] = rows

    (args.out_dir / "summary_stage2c.json").write_text(json.dumps(all_results, indent=2) + "\n", encoding="utf-8")

    # Figure 1: 30-day SoH trajectory & calendar vs cycling losses (P0..P5)
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.2))
    p0_30 = []
    with (args.out_dir / "stage2c_30d_P0_synthetic.csv").open() as fh:
        import csv as _csv
        p0_30 = list(_csv.DictReader(fh))
    days_x = np.arange(1, 31)
    axes[0].plot(days_x, [float(r["soh_after_pct"]) for r in p0_30], label="P0: Sintético BAT26-45 (25 °C)", lw=1.8, ls="--", color="#111827")
    palette = {
        "P1_A_25C_res15": ("P1: A, 25 °C, res 15 %", "#047857"),
        "P2_A_Tamb_res15": ("P2: A, T_amb, res 15 %", "#1D4ED8"),
        "P3_A_TambP5_res15": ("P3: A, T_amb+5 °C, res 15 %", "#B91C1C"),
        "P4_A_Tamb_res10": ("P4: A, T_amb, res 10 %", "#7C3AED"),
        "P5_C_Tamb_res15": ("P5: C, T_amb, res 15 %", "#D97706"),
    }
    for k, (lbl, col) in palette.items():
        axes[0].plot(days_x, [r["soh_after_pct"] for r in stored_30d_deg[k]], label=lbl, lw=1.6, color=col)
    axes[0].set_xlabel("Día de operación"); axes[0].set_ylabel("SoH [%]")
    axes[0].set_title("Evolución del SoH acoplado a BLAST-Lite (30 días)")
    axes[0].legend(fontsize=8.5); axes[0].grid(alpha=0.25)

    # Bar chart of qLoss_t vs qLoss_EFC at Day 30
    bar_keys = ["P0_synthetic_25C", "P1_A_25C_res15_deg", "P2_A_Tamb_res15_deg", "P3_A_TambP5_res15_deg", "P4_A_Tamb_res10_deg", "P5_C_Tamb_res15_deg"]
    bar_lbls = ["P0\nSint.", "P1\nA 25°C", "P2\nA Tamb", "P3\nA +5°C", "P4\nA 10%", "P5\nC Tamb"]
    qt = [all_results["campaigns"][f"30d_{k}"]["qLoss_t_final"] * 100.0 for k in bar_keys]
    qe = [all_results["campaigns"][f"30d_{k}"]["qLoss_EFC_final"] * 100.0 for k in bar_keys]
    x = np.arange(len(bar_keys))
    axes[1].bar(x, qt, label="Pérdida calendario (qLoss_t)", color="#60A5FA")
    axes[1].bar(x, qe, bottom=qt, label="Pérdida cíclica (qLoss_EFC)", color="#F59E0B")
    axes[1].set_xticks(x, bar_lbls); axes[1].set_ylabel("Pérdida relativa BLAST [%]")
    axes[1].set_title("Descomposición calendario vs. cíclica (Día 30)")
    axes[1].legend(fontsize=9); axes[1].grid(axis="y", alpha=0.25)

    fig.tight_layout()
    fig.savefig(args.out_dir / "stage2c_30d_soh_losses.png", dpi=180)
    plt.close(fig)

    print("Stage 2C pilot complete! 30-day degradable summary:")
    for k in bar_keys:
        s = all_results["campaigns"][f"30d_{k}"]
        print(f"  {k:24s}: SoH={s['soh_final_pct']:.4f}% (dSoH={s['delta_soh_pp']:.4f}pp) | Qeff={s['q_eff_final_ah']:.4f} Ah | A_abs={s['throughput_abs_ah']:.2f} Ah | EFC_66={s['efc_nom_66ah']:.3f} | EFC_BLAST={s['efc_blast_internal']:.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
