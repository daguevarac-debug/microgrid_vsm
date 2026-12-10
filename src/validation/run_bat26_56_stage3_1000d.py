"""BAT26-56 Stage 3 Final: 1000-day Operational Aging Campaign (NASA POWER 2023-2025 + IEEE European LV)."""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
import platform
import subprocess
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
from validation.run_bat26_56_stage2b_pilot import load_ieee_european_lv_profile
from validation.run_bat26_56_stage2c_pilot import run_p0_synthetic

CHECKPOINT_DAYS = (100, 250, 365, 500, 730, 1000)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def load_nasa_power_multiyear(paths: list[Path], target_days: int = 1000) -> dict:
    """Load and concatenate contiguous NASA POWER hourly LST JSON files without gaps or synthetic fill."""
    tz_bogota = timezone(timedelta(hours=-5))
    timestamps, ghi, t2m, ws10m = [], [], [], []
    file_hashes = {}
    year_hours = {}
    prev_dt = None

    for p in paths:
        raw = p.read_bytes()
        file_hashes[p.name] = hashlib.sha256(raw).hexdigest()
        data = json.loads(raw)
        params = data["properties"]["parameter"]
        fill = data["header"]["fill_value"]
        if data["header"].get("time_standard") != "LST":
            raise ValueError(f"Expected LST time_standard in {p.name}")
        keys = sorted(params["ALLSKY_SFC_SW_DWN"].keys())
        year_hours[p.name] = len(keys)
        for k in keys:
            dt = datetime.strptime(k, "%Y%m%d%H").replace(tzinfo=tz_bogota)
            if prev_dt is not None and (dt - prev_dt).total_seconds() != 3600.0:
                raise ValueError(f"Non-contiguous NASA POWER timestamp at {k} (prev={prev_dt.isoformat()})")
            prev_dt = dt
            g_val = float(params["ALLSKY_SFC_SW_DWN"][k])
            t_val = float(params["T2M"][k])
            w_val = float(params["WS10M"][k])
            if any(v == fill or not math.isfinite(v) for v in (g_val, t_val, w_val)):
                raise ValueError(f"Missing/invalid NASA POWER value at {k} in {p.name}")
            timestamps.append(dt.isoformat())
            ghi.append(g_val)
            t2m.append(t_val)
            ws10m.append(w_val)

    need_h = target_days * 24
    if len(timestamps) < need_h:
        raise ValueError(f"Need {need_h} hours, got {len(timestamps)}")

    return {
        "file_hashes": file_hashes,
        "year_hours": year_hours,
        "leap_day_2024_present": "2024-02-29T00:00:00-05:00" in timestamps,
        "timezone": "America/Bogota (UTC-05:00, LST)",
        "total_hours_loaded": len(timestamps),
        "hours_used": need_h,
        "start_timestamp": timestamps[0],
        "end_timestamp_used": timestamps[need_h - 1],
        "timestamps": timestamps[:need_h],
        "ghi_w_m2": ghi[:need_h],
        "t2m_c": t2m[:need_h],
        "ws10m_m_s": ws10m[:need_h],
    }


def extract_checkpoints(rows: list[dict], scenario_name: str, is_p0: bool = False) -> list[dict]:
    """Extract cumulative checkpoint metrics at days 100, 250, 365, 500, 730, 1000 (up to days_completed)."""
    by_day = {int(round(r["day"])): r for r in rows}
    max_day = max(by_day.keys())
    out = []
    cum_load = cum_sup = cum_ens = cum_curt = 0.0
    prev_d = 0
    for cp in CHECKPOINT_DAYS:
        if cp > max_day:
            continue
        if not is_p0:
            for d in range(prev_d + 1, cp + 1):
                rd = by_day[d]
                cum_load += rd["e_load_kwh"]
                cum_sup += rd["e_supplied_kwh"]
                cum_ens += rd["e_ens_kwh"]
                cum_curt += rd["e_curt_kwh"]
            prev_d = cp
        r = by_day[cp]
        out.append({
            "scenario": scenario_name,
            "day": cp,
            "soh_pct": r["soh_after_pct"],
            "q_eff_ah": r["q_eff_after_ah"],
            "r0_unit_1rc_after_ohm": r.get("r0_unit_1rc_after_ohm"),
            "qLoss_t_pct": 100.0 * r["qLoss_t"],
            "qLoss_EFC_pct": 100.0 * r["qLoss_EFC"],
            "throughput_abs_ah": r["throughput_abs_ah"],
            "efc_eff": r["efc_eff"],
            "efc_ini_44_1ah": r["efc_ini_44_1ah"],
            "efc_nom_66ah": r["efc_nom_66ah"],
            "efc_blast_internal": r["efc_blast_internal"],
            "cum_inventory_shift_ah": r.get("cum_inventory_shift_ah"),
            "e_ens_cum_kwh": None if is_p0 else cum_ens,
            "demand_coverage_cum_pct": None if is_p0 else ((100.0 * cum_sup / cum_load) if cum_load > 0 else 100.0),
            "e_curt_cum_kwh": None if is_p0 else cum_curt,
        })
    return out


def verify_2023_prefix(rows: list[dict], annual_summary: dict, key: str) -> dict:
    """Verify exact reproduction of the 2023 annual campaign (day 365) under identical boundary conditions."""
    d365 = rows[364]
    cum_ens = sum(r["e_ens_kwh"] for r in rows[:365])
    cum_curt = sum(r["e_curt_kwh"] for r in rows[:365])
    cum_sup = sum(r["e_supplied_kwh"] for r in rows[:365])
    checks = {
        "soh_final_pct_diff": abs(d365["soh_after_pct"] - annual_summary["soh_final_pct"]),
        "q_eff_final_ah_diff": abs(d365["q_eff_after_ah"] - annual_summary["q_eff_final_ah"]),
        "qLoss_t_diff": abs(d365["qLoss_t"] - annual_summary["qLoss_t_final"]),
        "qLoss_EFC_diff": abs(d365["qLoss_EFC"] - annual_summary["qLoss_EFC_final"]),
        "efc_eff_diff": abs(d365["efc_eff"] - annual_summary["efc_eff"]),
        "throughput_abs_ah_diff": abs(d365["throughput_abs_ah"] - annual_summary["throughput_abs_ah"]),
        "e_ens_kwh_diff": abs(cum_ens - annual_summary["e_ens_kwh"]),
        "e_curt_kwh_diff": abs(cum_curt - annual_summary["e_curt_kwh"]),
        "e_supplied_kwh_diff": abs(cum_sup - annual_summary["e_supplied_kwh"]),
    }
    max_diff = max(checks.values())
    if max_diff > 1e-5:
        raise AssertionError(f"2023 prefix mismatch for {key}: max_diff={max_diff}, checks={checks}")
    return {"max_diff": max_diff, "checks": checks, "passed": True}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--nasa-dir", type=Path, required=True)
    parser.add_argument("--ieee-dir", type=Path, required=True)
    parser.add_argument("--annual-summary", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    nasa_paths = [
        args.nasa_dir / "nasa_power_uribia_2023_hourly_lst.json",
        args.nasa_dir / "nasa_power_uribia_2024_hourly_lst.json",
        args.nasa_dir / "nasa_power_uribia_2025_hourly_lst.json",
    ]
    nasa = load_nasa_power_multiyear(nasa_paths, target_days=1000)
    ieee = load_ieee_european_lv_profile(args.ieee_dir)
    annual_ref = json.loads(args.annual_summary.read_text(encoding="utf-8"))["annual_365d_summaries"]

    n_h = 1000 * 24
    ghi = nasa["ghi_w_m2"]
    tamb = nasa["t2m_c"]
    norm_h = ieee["norm_hourly"]
    load_A = [norm_h[h % 24] * 1500.0 for h in range(n_h)]
    load_C = [norm_h[h % 24] * 3000.0 for h in range(n_h)]
    t25 = [25.0] * n_h
    tamb_p5 = [t + 5.0 for t in tamb]

    # Sensitivity window temporal reference (days 29..58 of 2023: 2023-01-29 to 2023-02-27)
    sens_start_h = 28 * 24
    sens_end_h = (28 + 30) * 24
    sens_meta = {
        "start_timestamp": nasa["timestamps"][sens_start_h],
        "end_timestamp": nasa["timestamps"][sens_end_h - 1],
        "hours": sens_end_h - sens_start_h,
    }

    # Run P0 (BAT26-45 synthetic 0.5 C, 25 C)
    p0_rows, p0_sum = run_p0_synthetic(days=1000)
    _write_csv(out_dir / "stage3_1000d_P0_synthetic_daily.csv", p0_rows)

    scenarios_spec = {
        "P1_A_25C_res15": (load_A, t25, 0.15),
        "P2_A_Tamb_res15": (load_A, tamb, 0.15),
        "P3_A_TambP5_res15": (load_A, tamb_p5, 0.15),
        "P4_A_Tamb_res10": (load_A, tamb, 0.10),
        "P5_C_Tamb_res15": (load_C, tamb, 0.15),
    }

    summaries = {"P0_synthetic_25C": p0_sum}
    prefix_checks = {}
    checkpoint_rows = extract_checkpoints(p0_rows, "P0_synthetic_25C", is_p0=True)
    deg_rows_map = {}

    for name, (load_arr, tbess_arr, soc_res) in scenarios_spec.items():
        for deg in (True, False):
            tag = "deg" if deg else "const"
            key = f"{name}_{tag}"
            rows, summ = run_coupled_blast_campaign(
                days=1000,
                ghi_hourly_w_m2=ghi,
                t_amb_hourly_c=tamb,
                p_load_hourly_w=load_arr,
                t_bess_hourly_c=tbess_arr,
                soc_res=soc_res,
                dt_s=300.0,
                window_hours=24,
                degradable=deg,
                soh_min=0.50,
            )
            summaries[key] = summ
            _write_csv(out_dir / f"stage3_1000d_{key}_daily.csv", rows)
            prefix_checks[key] = verify_2023_prefix(rows, annual_ref[key], key)
            checkpoint_rows.extend(extract_checkpoints(rows, key, is_p0=False))
            if deg:
                deg_rows_map[name] = rows

    _write_csv(out_dir / "stage3_1000d_checkpoints.csv", checkpoint_rows)

    # Definitive Thesis Figures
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

    fig1, axes1 = plt.subplots(1, 2, figsize=(13.5, 5.2), dpi=200)
    for name, rows in deg_rows_map.items():
        d_arr = [r["day"] for r in rows]
        axes1[0].plot(d_arr, [r["soh_after_pct"] for r in rows], color=colors[name], lw=1.8, label=labels[name])
        axes1[1].plot(d_arr, [100.0 * r["qLoss_t"] for r in rows], "--", color=colors[name], lw=1.3, alpha=0.85)
        axes1[1].plot(d_arr, [100.0 * r["qLoss_EFC"] for r in rows], "-", color=colors[name], lw=1.6, label=labels[name])
        if summaries[f"{name}_deg"]["stopped_at_soh_min"]:
            td = summaries[f"{name}_deg"]["threshold_day"]
            axes1[0].scatter([td], [rows[-1]["soh_after_pct"]], color=colors[name], s=45, zorder=5)

    axes1[0].plot([r["day"] for r in p0_rows], [r["soh_after_pct"] for r in p0_rows], "k:", lw=1.6, label="P0: BAT26-45 (0.5 C, 25 °C)")
    axes1[0].axhline(50.0, color="gray", linestyle="-.", lw=1.1, label="SoH_min = 50% (ADR-001)")
    axes1[0].set_title("1000-Day SoH Trajectory (NASA POWER 2023–2025)")
    axes1[0].set_xlabel("Operating Day")
    axes1[0].set_ylabel("SoH [%] (ref. 66 Ah)")
    axes1[0].grid(True, alpha=0.3)
    axes1[0].legend(fontsize=8)

    axes1[1].set_title("BLAST-Lite Relative Losses: Calendar (--) vs Cyclic (-)")
    axes1[1].set_xlabel("Operating Day")
    axes1[1].set_ylabel("Relative Capacity Loss [%]")
    axes1[1].grid(True, alpha=0.3)
    axes1[1].legend(fontsize=8)
    fig1.tight_layout()
    fig1.savefig(out_dir / "fig_1000d_soh_and_losses.png")
    plt.close(fig1)

    # Constant vs Degradable energetic comparison
    fig2, axes2 = plt.subplots(1, 2, figsize=(13.5, 5.2), dpi=200)
    sc_names = list(scenarios_spec.keys())
    short_lbls = ["P1\n(25°C)", "P2\n(Tamb)", "P3\n(Tamb+5)", "P4\n(res10%)", "P5\n(3kW)"]
    x = np.arange(len(sc_names))
    w = 0.36
    cov_deg = [summaries[f"{n}_deg"]["demand_coverage_pct"] for n in sc_names]
    cov_con = [summaries[f"{n}_const"]["demand_coverage_pct"] for n in sc_names]
    efc_deg = [summaries[f"{n}_deg"]["efc_eff"] for n in sc_names]
    efc_con = [summaries[f"{n}_const"]["efc_eff"] for n in sc_names]

    axes2[0].bar(x - w/2, cov_con, width=w, label="Constant Q_eff (44.1 Ah)", color="#7f7f7f")
    axes2[0].bar(x + w/2, cov_deg, width=w, label="Degradable Q_eff (BLAST-Lite)", color="#1f77b4")
    for idx, n in enumerate(sc_names):
        dc = summaries[f"{n}_deg"]["days_completed"]
        if dc < 1000:
            axes2[0].text(idx + w/2, cov_deg[idx] + 1.0, f"{int(dc)}d*", ha="center", fontsize=8, color="#d62728")
    axes2[0].set_xticks(x)
    axes2[0].set_xticklabels(short_lbls)
    axes2[0].set_ylabel("Demand Coverage [%]")
    axes2[0].set_title("1000-Day Demand Coverage (*stopped at SoH_min)")
    axes2[0].set_ylim(0, 108)
    axes2[0].grid(True, axis="y", alpha=0.3)
    axes2[0].legend(fontsize=8)

    axes2[1].bar(x - w/2, efc_con, width=w, label="Constant Q_eff (44.1 Ah)", color="#7f7f7f")
    axes2[1].bar(x + w/2, efc_deg, width=w, label="Degradable Q_eff (BLAST-Lite)", color="#2ca02c")
    axes2[1].set_xticks(x)
    axes2[1].set_xticklabels(short_lbls)
    axes2[1].set_ylabel("Effective Equivalent Full Cycles (EFC_eff)")
    axes2[1].set_title("Cumulative EFC_eff over Completed Horizon")
    axes2[1].grid(True, axis="y", alpha=0.3)
    axes2[1].legend(fontsize=8)
    fig2.tight_layout()
    fig2.savefig(out_dir / "fig_1000d_const_vs_deg_energy.png")
    plt.close(fig2)

    summary_payload = {
        "campaign": "BAT26-56 Stage 3 Final: 1000-Day Operational Aging (2023-2025)",
        "nasa_power_continuity": {k: v for k, v in nasa.items() if k not in ("timestamps", "ghi_w_m2", "t2m_c", "ws10m_m_s")},
        "sensitivity_window_reference_30d_P2": sens_meta,
        "prefix_2023_reproduction_checks": prefix_checks,
        "summaries_1000d": summaries,
        "checkpoints": checkpoint_rows,
    }
    (out_dir / "summary_stage3_1000d.json").write_text(json.dumps(summary_payload, indent=2), encoding="utf-8")

    git_commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO, text=True).strip()
    git_branch = subprocess.check_output(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=REPO, text=True).strip()
    output_hashes = {
        p.name: _sha256(p)
        for p in sorted(out_dir.iterdir())
        if p.is_file() and p.name != "manifest_stage3_1000d.json"
    }
    manifest = {
        "git_branch": git_branch,
        "git_commit_before_stage3_1000d": git_commit,
        "python_version": platform.python_version(),
        "blast_lite_hashes": summaries["P2_A_Tamb_res15_deg"]["blast_hashes"],
        "inputs": {
            **nasa["file_hashes"],
            "ieee_Loads.csv": ieee["loads_csv_sha256"],
        },
        "code": {
            "src/bess/quasistatic_blast_coupling.py": _sha256(SRC / "bess" / "quasistatic_blast_coupling.py"),
            "src/validation/test_bat26_56_blast_coupling.py": _sha256(SRC / "validation" / "test_bat26_56_blast_coupling.py"),
            "src/validation/run_bat26_56_stage3_1000d.py": _sha256(Path(__file__)),
        },
        "outputs": output_hashes,
    }
    (out_dir / "manifest_stage3_1000d.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Stage 3 1000-day campaign complete. Outputs written to {out_dir}")


if __name__ == "__main__":
    main()
