"""BAT26-56 Stage 3: Annual Operational Aging Campaign (365 days, NASA POWER 2023 + IEEE European LV)."""
from __future__ import annotations

import argparse
import csv
import hashlib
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

from bess.quasistatic_blast_coupling import run_coupled_blast_campaign
from validation.run_bat26_56_stage2b_pilot import (
    load_ieee_european_lv_profile,
    load_nasa_power_2023,
)
from validation.run_bat26_56_stage2c_pilot import run_p0_synthetic

MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MONTH_DAYS_2023 = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def aggregate_monthly(rows: list[dict]) -> list[dict]:
    """Aggregate daily window_rows (window_hours=24) into 12 calendar months of 2023."""
    monthly = []
    day_cursor = 0
    prev_cum = {
        "throughput_abs_ah": 0.0,
        "efc_eff": 0.0,
        "efc_ini_44_1ah": 0.0,
        "efc_nom_66ah": 0.0,
        "efc_blast_internal": 0.0,
    }
    for m_idx, (m_name, m_days) in enumerate(zip(MONTH_NAMES, MONTH_DAYS_2023), start=1):
        chunk = [r for r in rows if day_cursor < r["day"] <= day_cursor + m_days]
        day_cursor += m_days
        if not chunk:
            break
        last = chunk[-1]
        e_load = sum(r["e_load_kwh"] for r in chunk)
        e_sup = sum(r["e_supplied_kwh"] for r in chunk)
        monthly.append({
            "month": m_idx,
            "month_name": m_name,
            "days_in_month": len(chunk),
            "soh_end_pct": last["soh_after_pct"],
            "q_eff_end_ah": last["q_eff_after_ah"],
            "r0_unit_1rc_end_ohm": last["r0_unit_1rc_ohm"],
            "q_blast_end": last["q_blast"],
            "qLoss_t_end": last["qLoss_t"],
            "qLoss_EFC_end": last["qLoss_EFC"],
            "charge_inventory_shift_month_ah": sum(r["charge_inventory_shift_ah"] for r in chunk),
            "cum_inventory_shift_end_ah": last["cum_inventory_shift_ah"],
            "t_bess_mean_c": sum(r["t_bess_mean_c"] for r in chunk) / len(chunk),
            "throughput_abs_month_ah": last["throughput_abs_ah"] - prev_cum["throughput_abs_ah"],
            "efc_eff_month": last["efc_eff"] - prev_cum["efc_eff"],
            "efc_ini_44_1ah_month": last["efc_ini_44_1ah"] - prev_cum["efc_ini_44_1ah"],
            "efc_nom_66ah_month": last["efc_nom_66ah"] - prev_cum["efc_nom_66ah"],
            "efc_blast_internal_month": last["efc_blast_internal"] - prev_cum["efc_blast_internal"],
            "efc_blast_internal_cum": last["efc_blast_internal"],
            "e_pv_avail_kwh": sum(r["e_pv_avail_kwh"] for r in chunk),
            "e_load_kwh": e_load,
            "e_supplied_kwh": e_sup,
            "demand_coverage_pct": (100.0 * e_sup / e_load) if e_load > 0 else 100.0,
            "e_ens_kwh": sum(r["e_ens_kwh"] for r in chunk),
            "e_curt_kwh": sum(r["e_curt_kwh"] for r in chunk),
            "e_loss_inv_kwh": sum(r["e_loss_inv_kwh"] for r in chunk),
            "e_loss_dcdc_kwh": sum(r["e_loss_dcdc_kwh"] for r in chunk),
        })
        for k in prev_cum:
            prev_cum[k] = last[k]
    return monthly


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--nasa-json", type=Path, required=True)
    parser.add_argument("--ieee-dir", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    nasa = load_nasa_power_2023(args.nasa_json)
    ieee = load_ieee_european_lv_profile(args.ieee_dir)

    ghi_8760 = nasa["ghi_w_m2"]
    tamb_8760 = nasa["t2m_c"]
    norm_h = ieee["norm_hourly"]
    load_A_8760 = [norm_h[h % 24] * 1500.0 for h in range(8760)]
    load_C_8760 = [norm_h[h % 24] * 3000.0 for h in range(8760)]
    t25_8760 = [25.0] * 8760
    tamb_p5_8760 = [t + 5.0 for t in tamb_8760]

    # 1. Window-frequency sensitivity (12h, 24h, 48h) on 30-day Scenario P2 (A, T_amb, res 15%)
    # Representative 30-day window starting day 28 (same pilot start day 28 used in Stage 2B/2C)
    start_h = 28 * 24
    end_h = (28 + 30) * 24
    sens_results = {}
    for wh in (12, 24, 48):
        _, s = run_coupled_blast_campaign(
            days=30,
            ghi_hourly_w_m2=ghi_8760[start_h:end_h],
            t_amb_hourly_c=tamb_8760[start_h:end_h],
            p_load_hourly_w=load_A_8760[start_h:end_h],
            t_bess_hourly_c=tamb_8760[start_h:end_h],
            soc_res=0.15,
            dt_s=300.0,
            window_hours=wh,
            degradable=True,
        )
        sens_results[f"{wh}h"] = s

    # 2. Annual 365-day campaign: P0 (synthetic BAT26-45 25 C) + P1-P5 (deg & const)
    p0_rows, p0_sum = run_p0_synthetic(days=365)
    _write_csv(out_dir / "stage3_365d_P0_synthetic_daily.csv", p0_rows)

    scenarios_spec = {
        "P1_A_25C_res15": (load_A_8760, t25_8760, 0.15),
        "P2_A_Tamb_res15": (load_A_8760, tamb_8760, 0.15),
        "P3_A_TambP5_res15": (load_A_8760, tamb_p5_8760, 0.15),
        "P4_A_Tamb_res10": (load_A_8760, tamb_8760, 0.10),
        "P5_C_Tamb_res15": (load_C_8760, tamb_8760, 0.15),
    }

    annual_summaries = {"P0_synthetic_25C": p0_sum}
    monthly_tables = {}
    daily_deg_rows = {}

    for name, (load_arr, tbess_arr, soc_res) in scenarios_spec.items():
        for deg in (True, False):
            tag = "deg" if deg else "const"
            key = f"{name}_{tag}"
            rows, summ = run_coupled_blast_campaign(
                days=365,
                ghi_hourly_w_m2=ghi_8760,
                t_amb_hourly_c=tamb_8760,
                p_load_hourly_w=load_arr,
                t_bess_hourly_c=tbess_arr,
                soc_res=soc_res,
                dt_s=300.0,
                window_hours=24,
                degradable=deg,
                soh_min=0.50,
            )
            annual_summaries[key] = summ
            _write_csv(out_dir / f"stage3_365d_{key}_daily.csv", rows)
            m_rows = aggregate_monthly(rows)
            monthly_tables[key] = m_rows
            _write_csv(out_dir / f"stage3_365d_{key}_monthly.csv", m_rows)
            if deg:
                daily_deg_rows[name] = rows

    # 3. Comparative scientific figures
    fig, axes = plt.subplots(1, 2, figsize=(13, 5), dpi=180)
    colors = {
        "P1_A_25C_res15": "#1f77b4",
        "P2_A_Tamb_res15": "#2ca02c",
        "P3_A_TambP5_res15": "#d62728",
        "P4_A_Tamb_res10": "#9467bd",
        "P5_C_Tamb_res15": "#ff7f0e",
    }
    labels = {
        "P1_A_25C_res15": "P1: A (1.5 kW), 25 °C, res 15%",
        "P2_A_Tamb_res15": "P2: A (1.5 kW), Tamb, res 15%",
        "P3_A_TambP5_res15": "P3: A (1.5 kW), Tamb+5 °C, res 15%",
        "P4_A_Tamb_res10": "P4: A (1.5 kW), Tamb, res 10%",
        "P5_C_Tamb_res15": "P5: C (3.0 kW), Tamb, res 15%",
    }
    for name, rows in daily_deg_rows.items():
        days_arr = [r["day"] for r in rows]
        soh_arr = [r["soh_after_pct"] for r in rows]
        cal_arr = [100.0 * r["qLoss_t"] for r in rows]
        cyc_arr = [100.0 * r["qLoss_EFC"] for r in rows]
        axes[0].plot(days_arr, soh_arr, label=labels[name], color=colors[name], lw=1.8)
        axes[1].plot(days_arr, cal_arr, linestyle="--", color=colors[name], lw=1.3, alpha=0.85)
        axes[1].plot(days_arr, cyc_arr, linestyle="-", color=colors[name], lw=1.6, label=labels[name])

    p0_days = [r["day"] for r in p0_rows]
    axes[0].plot(p0_days, [r["soh_after_pct"] for r in p0_rows], "k:", lw=1.6, label="P0: BAT26-45 (0.5 C, 25 °C)")
    axes[0].axhline(50.0, color="gray", linestyle="-.", lw=1.0, label="SoH_min = 50% (ADR-001)")
    axes[0].set_title("Annual SoH Trajectory (365 days, NASA POWER 2023)")
    axes[0].set_xlabel("Day")
    axes[0].set_ylabel("SoH [%] (ref. 66 Ah)")
    axes[0].grid(True, alpha=0.3)
    axes[0].legend(fontsize=8)

    axes[1].set_title("BLAST-Lite Relative Losses: Calendar (--) vs Cyclic (-)")
    axes[1].set_xlabel("Day")
    axes[1].set_ylabel("Relative Capacity Loss [%]")
    axes[1].grid(True, alpha=0.3)
    axes[1].legend(fontsize=8)
    fig.tight_layout()
    fig1_path = out_dir / "stage3_annual_soh_losses.png"
    fig.savefig(fig1_path)
    plt.close(fig)

    # Monthly ENS & EFC comparison figure (P2 vs P5 degradable)
    fig2, axes2 = plt.subplots(1, 2, figsize=(13, 5), dpi=180)
    x = np.arange(12)
    w = 0.28
    for idx, (sc_key, lbl, col) in enumerate([
        ("P2_A_Tamb_res15_deg", "P2 (A, 1.5 kW)", "#2ca02c"),
        ("P4_A_Tamb_res10_deg", "P4 (A, 1.5 kW, res 10%)", "#9467bd"),
        ("P5_C_Tamb_res15_deg", "P5 (C, 3.0 kW)", "#ff7f0e"),
    ]):
        m_list = monthly_tables[sc_key]
        ens_vals = [m["e_ens_kwh"] for m in m_list]
        efc_vals = [m["efc_eff_month"] for m in m_list]
        axes2[0].bar(x + (idx - 1) * w, ens_vals, width=w, label=lbl, color=col)
        axes2[1].bar(x + (idx - 1) * w, efc_vals, width=w, label=lbl, color=col)

    axes2[0].set_xticks(x)
    axes2[0].set_xticklabels(MONTH_NAMES)
    axes2[0].set_title("Monthly Energy Not Supplied (ENS) [kWh]")
    axes2[0].set_ylabel("ENS [kWh/month]")
    axes2[0].grid(True, axis="y", alpha=0.3)
    axes2[0].legend(fontsize=8)

    axes2[1].set_xticks(x)
    axes2[1].set_xticklabels(MONTH_NAMES)
    axes2[1].set_title("Monthly Effective Equivalent Full Cycles (EFC_eff)")
    axes2[1].set_ylabel("EFC_eff [cycles/month]")
    axes2[1].grid(True, axis="y", alpha=0.3)
    axes2[1].legend(fontsize=8)
    fig2.tight_layout()
    fig2_path = out_dir / "stage3_monthly_energy_efc.png"
    fig2.savefig(fig2_path)
    plt.close(fig2)

    summary_payload = {
        "campaign": "BAT26-56 Stage 3 Annual Operational Aging (365 days)",
        "inputs": {
            "nasa_power_2023_sha256": nasa["sha256"],
            "ieee_loads_csv_sha256": ieee["loads_csv_sha256"],
            "dt_s": 300.0,
            "window_hours_annual": 24,
            "soh_min": 0.50,
            "q_init_case_ah": 44.1,
            "q_nom_ref_ah": 66.0,
        },
        "window_frequency_sensitivity_30d_P2": sens_results,
        "annual_365d_summaries": annual_summaries,
        "monthly_365d_tables": monthly_tables,
    }
    sum_path = out_dir / "summary_stage3_annual.json"
    sum_path.write_text(json.dumps(summary_payload, indent=2), encoding="utf-8")

    # Reproducibility manifest with SHA-256 hashes
    output_hashes = {
        p.name: _sha256(p)
        for p in sorted(out_dir.iterdir())
        if p.is_file() and p.name != "manifest_stage3_annual.json"
    }
    manifest = {
        "inputs": {
            str(args.nasa_json): nasa["sha256"],
            str(args.ieee_dir / "Loads.csv"): ieee["loads_csv_sha256"],
        },
        "code": {
            "src/bess/quasistatic_blast_coupling.py": _sha256(SRC / "bess" / "quasistatic_blast_coupling.py"),
            "src/validation/test_bat26_56_blast_coupling.py": _sha256(SRC / "validation" / "test_bat26_56_blast_coupling.py"),
            "src/validation/run_bat26_56_stage3_annual.py": _sha256(Path(__file__)),
        },
        "outputs": output_hashes,
    }
    (out_dir / "manifest_stage3_annual.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Stage 3 annual campaign complete. Outputs written to {out_dir}")


if __name__ == "__main__":
    main()
