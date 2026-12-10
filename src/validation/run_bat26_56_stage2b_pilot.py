"""BAT26-56 Stage 2B: Quasi-static energy model pilot (7-day & 30-day) on Uribia, La Guajira."""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
import math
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

from quasistatic_microgrid import QuasiStaticConfig, simulate_quasistatic_series


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_nasa_power_2023(path: Path) -> dict:
    raw = path.read_bytes()
    data = json.loads(raw)
    params = data["properties"]["parameter"]
    fill = data["header"]["fill_value"]
    keys = sorted(params["ALLSKY_SFC_SW_DWN"].keys())
    if len(keys) != 8760:
        raise ValueError(f"Expected 8760 hourly keys, got {len(keys)}")

    tz_bogota = timezone(timedelta(hours=-5))
    timestamps, ghi, t2m, ws10m = [], [], [], []
    prev_dt = None
    for k in keys:
        dt = datetime.strptime(k, "%Y%m%d%H").replace(tzinfo=tz_bogota)
        if prev_dt is not None and (dt - prev_dt).total_seconds() != 3600.0:
            raise ValueError(f"Non-contiguous NASA POWER timestamp at {k}")
        prev_dt = dt
        g_val = float(params["ALLSKY_SFC_SW_DWN"][k])
        t_val = float(params["T2M"][k])
        w_val = float(params["WS10M"][k])
        if any(v == fill or not math.isfinite(v) for v in (g_val, t_val, w_val)):
            raise ValueError(f"Missing/invalid NASA POWER value at {k}")
        timestamps.append(dt.isoformat())
        ghi.append(g_val)
        t2m.append(t_val)
        ws10m.append(w_val)

    return {
        "sha256": hashlib.sha256(raw).hexdigest(),
        "timezone": "America/Bogota (UTC-05:00, LST)",
        "hours": len(keys),
        "timestamps": timestamps,
        "ghi_w_m2": ghi,
        "t2m_c": t2m,
        "ws10m_m_s": ws10m,
    }


def load_ieee_european_lv_profile(csv_dir: Path) -> dict:
    loads_path = csv_dir / "Loads.csv"
    loads_raw = loads_path.read_bytes()
    load_rows = list(csv.DictReader(
        line for line in loads_raw.decode("utf-8-sig").splitlines()
        if not line.lstrip().startswith("#")
    ))
    agg_1min = np.zeros(1440, dtype=float)
    profile_hashes = {}
    for row in load_rows:
        idx = int("".join(c for c in row["Yearly"] if c.isdigit()))
        kw_base = float(row.get("kW", 1.0))
        p_path = csv_dir / "Load Profiles" / f"Load_profile_{idx}.csv"
        raw = p_path.read_bytes()
        profile_hashes[p_path.name] = hashlib.sha256(raw).hexdigest()
        pts = [float(r["mult"]) * kw_base for r in csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))]
        if len(pts) != 1440:
            raise ValueError(f"Profile {idx} has {len(pts)} points")
        agg_1min += np.asarray(pts, dtype=float)

    hourly_kw = agg_1min.reshape(24, 60).mean(axis=1)
    qtr_kw = agg_1min.reshape(96, 15).mean(axis=1)
    peak_h_kw = float(np.max(hourly_kw))
    peak_q_kw = float(np.max(qtr_kw))
    norm_hourly = (hourly_kw / peak_h_kw).tolist()
    norm_qtr = (qtr_kw / peak_h_kw).tolist()  # normalized to same hourly peak for consistent daily energy
    return {
        "source_dir": str(csv_dir),
        "loads_csv_sha256": hashlib.sha256(loads_raw).hexdigest(),
        "num_profiles": len(load_rows),
        "raw_hourly_peak_kw": peak_h_kw,
        "raw_15min_peak_kw": peak_q_kw,
        "raw_daily_kwh": float(np.sum(hourly_kw)),
        "load_factor_hourly": float(np.mean(hourly_kw) / peak_h_kw),
        "norm_hourly": norm_hourly,
        "norm_15min": norm_qtr,
    }


def select_7day_pilot_window(ghi_hourly: list[float]) -> dict:
    """Criterion: 7-day block with highest daily-GHI std dev among weeks within +/-10% of annual mean."""
    daily_kwh = [sum(ghi_hourly[d * 24:(d + 1) * 24]) / 1000.0 for d in range(365)]
    annual_mean = float(np.mean(daily_kwh))
    best = None
    for start_day in range(0, 365 - 30 + 1, 7):
        w7 = daily_kwh[start_day:start_day + 7]
        m7 = float(np.mean(w7))
        if abs(m7 - annual_mean) <= 0.10 * annual_mean:
            sd7 = float(np.std(w7, ddof=1))
            if best is None or sd7 > best["daily_ghi_std_kwh_m2"]:
                best = {
                    "start_day_idx": start_day,
                    "daily_ghi_mean_kwh_m2": m7,
                    "daily_ghi_std_kwh_m2": sd7,
                    "annual_mean_kwh_m2": annual_mean,
                }
    assert best is not None
    return best


def _write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--nasa-json", type=Path, required=True)
    ap.add_argument("--pvgis-json", type=Path, required=True)
    ap.add_argument("--ieee-lv-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    nasa = load_nasa_power_2023(args.nasa_json)
    pvgis_sha = _sha256(args.pvgis_json)
    load_prof = load_ieee_european_lv_profile(args.ieee_lv_dir)

    win = select_7day_pilot_window(nasa["ghi_w_m2"])
    d0 = win["start_day_idx"]
    h0 = d0 * 24

    cfg = QuasiStaticConfig()
    results = {
        "provenance": {
            "nasa_power_2023_sha256": nasa["sha256"],
            "nasa_timezone": nasa["timezone"],
            "nasa_hours": nasa["hours"],
            "pvgis_era5_2020_sha256": pvgis_sha,
            "pvgis_note": "Metadata/hash verified only; PVGIS 2020 is NOT used as cross-validation of NASA 2023.",
            "ieee_lv_loads_csv_sha256": load_prof["loads_csv_sha256"],
            "ieee_lv_raw_peak_kw": load_prof["raw_hourly_peak_kw"],
            "ieee_lv_raw_daily_kwh": load_prof["raw_daily_kwh"],
            "ieee_lv_load_factor": load_prof["load_factor_hourly"],
            "pilot_window_criterion": "Highest daily-GHI std dev among 7-day blocks within +/-10% of annual mean (5.752 kWh/m2/day), with 30-day extension available.",
            "pilot_start_day_idx": d0,
            "pilot_start_timestamp": nasa["timestamps"][h0],
        },
        "scenarios": {},
    }

    # Run 7-day and 30-day pilots for 3.0 kW nominal and 4.2 kW high-demand
    stored_30d_rows = {}
    for days in (7, 30):
        hrs = days * 24
        ghi_s = nasa["ghi_w_m2"][h0:h0 + hrs]
        t_s = nasa["t2m_c"][h0:h0 + hrs]
        for peak_kw, label in ((3.0, "3kw_nominal"), (4.2, "4p2kw_high")):
            p_load_s = [peak_kw * 1000.0 * load_prof["norm_hourly"][h % 24] for h in range(hrs)]
            rows, summary = simulate_quasistatic_series(
                ghi_series_w_m2=ghi_s,
                t_amb_series_c=t_s,
                p_load_series_w=p_load_s,
                dt_s=3600.0,
                cfg=cfg,
            )
            assert abs(summary["dc_balance_residual_kwh"]) < 1e-9
            assert abs(summary["ac_balance_residual_kwh"]) < 1e-9
            assert summary["max_abs_i_unit_a"] <= cfg.unit_discharge_max_a + 1e-12
            assert summary["soc_min_observed"] >= cfg.soc_res - 1e-12
            assert summary["soc_max_observed"] <= cfg.soc_max + 1e-12
            key = f"{days}d_{label}"
            results["scenarios"][key] = summary
            _write_csv(args.out_dir / f"pilot_{key}.csv", rows)
            if days == 30:
                stored_30d_rows[label] = rows

    # Time-step sensitivity on 7-day 3.0 kW nominal: 1.0 h (168 steps) vs 0.25 h (672 steps, 15-min load)
    hrs7 = 7 * 24
    ghi_7_15m = [nasa["ghi_w_m2"][h0 + q // 4] for q in range(hrs7 * 4)]
    t_7_15m = [nasa["t2m_c"][h0 + q // 4] for q in range(hrs7 * 4)]
    load_7_15m = [3000.0 * load_prof["norm_15min"][q % 96] for q in range(hrs7 * 4)]
    rows_15m, sum_15m = simulate_quasistatic_series(
        ghi_series_w_m2=ghi_7_15m,
        t_amb_series_c=t_7_15m,
        p_load_series_w=load_7_15m,
        dt_s=900.0,
        cfg=cfg,
    )
    results["scenarios"]["7d_3kw_nominal_15min"] = sum_15m
    results["timestep_sensitivity_7d_3kw"] = {
        "delta_e_supplied_kwh": sum_15m["e_supplied_kwh"] - results["scenarios"]["7d_3kw_nominal"]["e_supplied_kwh"],
        "delta_e_ens_kwh": sum_15m["e_ens_kwh"] - results["scenarios"]["7d_3kw_nominal"]["e_ens_kwh"],
        "delta_e_curt_kwh": sum_15m["e_curt_kwh"] - results["scenarios"]["7d_3kw_nominal"]["e_curt_kwh"],
        "delta_throughput_ah": sum_15m["throughput_abs_ah"] - results["scenarios"]["7d_3kw_nominal"]["throughput_abs_ah"],
        "delta_efc_66ah": sum_15m["efc_nom_66ah"] - results["scenarios"]["7d_3kw_nominal"]["efc_nom_66ah"],
    }

    (args.out_dir / "summary.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")

    # Figure 1: 30-day pilot (3.0 kW vs 4.2 kW) SoC and PV/Load/ENS/Curtailment
    fig, axes = plt.subplots(3, 1, figsize=(12, 8.5), sharex=True)
    hrs_30 = np.arange(720) / 24.0
    r3 = stored_30d_rows["3kw_nominal"]
    r4 = stored_30d_rows["4p2kw_high"]
    axes[0].plot(hrs_30, [float(r["p_pv_avail_w"]) / 1000.0 for r in r3], label="PV disp. a 340 V [kW]", lw=1.2, color="#D97706")
    axes[0].plot(hrs_30, [float(r["p_load_w"]) / 1000.0 for r in r3], label="Demanda 3,0 kW", lw=1.1, color="#1D4ED8")
    axes[0].plot(hrs_30, [float(r["p_load_w"]) / 1000.0 for r in r4], label="Demanda 4,2 kW", lw=1.0, ls="--", color="#7C3AED")
    axes[0].set_ylabel("Potencia [kW]")
    axes[0].set_title("Piloto cuasiestático de 30 días — Uribia, La Guajira (NASA POWER 2023 + demanda IEEE LV)")
    axes[0].legend(ncol=3, fontsize=9)
    axes[0].grid(alpha=0.25)

    axes[1].plot(hrs_30, [float(r["soc_after"]) * 100.0 for r in r3], label="SoC (3,0 kW)", lw=1.4, color="#047857")
    axes[1].plot(hrs_30, [float(r["soc_after"]) * 100.0 for r in r4], label="SoC (4,2 kW)", lw=1.3, color="#B91C1C")
    axes[1].axhline(15.0, ls="--", color="#6B7280", lw=1.0, label="Reserva mín. (15 %)")
    axes[1].axhline(90.0, ls=":", color="#6B7280", lw=1.0, label="Límite sup. (90 %)")
    axes[1].set_ylabel("SoC [%]")
    axes[1].legend(ncol=4, fontsize=9)
    axes[1].grid(alpha=0.25)

    axes[2].plot(hrs_30, [float(r["i_unit_a"]) for r in r3], label="I_pack (3,0 kW)", lw=1.1, color="#0F766E")
    axes[2].plot(hrs_30, [float(r["i_unit_a"]) for r in r4], label="I_pack (4,2 kW)", lw=1.0, alpha=0.8, color="#DC2626")
    axes[2].axhline(10.0, ls="--", color="#374151", lw=0.9, label="Cota ±10 A (2p)")
    axes[2].axhline(-10.0, ls="--", color="#374151", lw=0.9)
    axes[2].set_ylabel("I_unit (2p) [A]")
    axes[2].set_xlabel("Tiempo desde inicio de ventana piloto [días]")
    axes[2].legend(ncol=3, fontsize=9)
    axes[2].grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(args.out_dir / "pilot_30d_power_soc.png", dpi=180)
    plt.close(fig)

    print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
