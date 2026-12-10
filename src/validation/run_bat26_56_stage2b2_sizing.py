"""BAT26-56 Stage 2B.2: Pure step-size sensitivity (60/15/5 min ZOH) and 30-day sizing (A-E)."""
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

from quasistatic_microgrid import QuasiStaticConfig, simulate_quasistatic_series
from validation.run_bat26_56_stage2b_pilot import (
    load_ieee_european_lv_profile,
    load_nasa_power_2023,
    select_7day_pilot_window,
)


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
    d0 = win["start_day_idx"]
    h0 = d0 * 24

    # 1. Pure numerical step-size sensitivity (60 min, 15 min, 5 min) using ZOH of exact hourly inputs (7 days, 3.0 kW, 10x1)
    hrs7 = 7 * 24
    ghi_7 = nasa["ghi_w_m2"][h0:h0 + hrs7]
    t_7 = nasa["t2m_c"][h0:h0 + hrs7]
    load_7_hourly = [3000.0 * load_prof["norm_hourly"][h % 24] for h in range(hrs7)]

    zoh_sensitivity = {}
    for step_min, sub in ((60, 1), (15, 4), (5, 12)):
        dt_s = float(step_min * 60)
        g_zoh = [ghi_7[i // sub] for i in range(hrs7 * sub)]
        t_zoh = [t_7[i // sub] for i in range(hrs7 * sub)]
        l_zoh = [load_7_hourly[i // sub] for i in range(hrs7 * sub)]
        _, s_zoh = simulate_quasistatic_series(
            ghi_series_w_m2=g_zoh,
            t_amb_series_c=t_zoh,
            p_load_series_w=l_zoh,
            dt_s=dt_s,
            cfg=QuasiStaticConfig(pv_strings_parallel=1),
        )
        assert s_zoh["voltage_envelope_violations"] == 0.0
        zoh_sensitivity[f"{step_min}min_zoh"] = s_zoh

    # Also compute 15-min subhourly demand profile comparison separately
    load_7_15m_sub = [3000.0 * load_prof["norm_15min"][q % 96] for q in range(hrs7 * 4)]
    _, s_15m_sub = simulate_quasistatic_series(
        ghi_series_w_m2=[ghi_7[i // 4] for i in range(hrs7 * 4)],
        t_amb_series_c=[t_7[i // 4] for i in range(hrs7 * 4)],
        p_load_series_w=load_7_15m_sub,
        dt_s=900.0,
        cfg=QuasiStaticConfig(pv_strings_parallel=1),
    )

    # 2. Five 30-day sizing scenarios (A-E)
    hrs30 = 30 * 24
    ghi_30 = nasa["ghi_w_m2"][h0:h0 + hrs30]
    t_30 = nasa["t2m_c"][h0:h0 + hrs30]
    scenarios_spec = [
        ("A_10x1_1p5kW", 1, 1.5),
        ("B_10x1_2p0kW", 1, 2.0),
        ("C_10x1_3p0kW", 1, 3.0),
        ("D_10x1_4p2kW", 1, 4.2),
        ("E_10x2_3p0kW", 2, 3.0),
    ]

    sizing_results = {}
    soc_traces = {}
    for name, n_par, peak_kw in scenarios_spec:
        p_load = [peak_kw * 1000.0 * load_prof["norm_hourly"][h % 24] for h in range(hrs30)]
        cfg = QuasiStaticConfig(pv_strings_parallel=n_par)
        rows, summary = simulate_quasistatic_series(
            ghi_series_w_m2=ghi_30,
            t_amb_series_c=t_30,
            p_load_series_w=p_load,
            dt_s=3600.0,
            cfg=cfg,
        )
        assert abs(summary["dc_balance_residual_kwh"]) < 1e-9
        assert abs(summary["ac_balance_residual_kwh"]) < 1e-9
        assert summary["voltage_envelope_violations"] == 0.0
        sizing_results[name] = summary
        soc_traces[name] = [float(r["soc_after"]) * 100.0 for r in rows]
        _write_csv(args.out_dir / f"sizing_30d_{name}.csv", rows)

    out_json = {
        "pilot_start_day_idx": d0,
        "pilot_start_timestamp": nasa["timestamps"][h0],
        "pure_step_sensitivity_zoh_7d_3kw": zoh_sensitivity,
        "subhourly_demand_15min_7d_3kw": s_15m_sub,
        "sizing_30d_scenarios": sizing_results,
    }
    (args.out_dir / "summary_stage2b2.json").write_text(json.dumps(out_json, indent=2) + "\n", encoding="utf-8")

    # Figure 1: Bar comparison across A-E (Coverage %, ENS, Curtailment, EFC_66Ah)
    labels = ["A\n10×1\n1,5 kW", "B\n10×1\n2,0 kW", "C\n10×1\n3,0 kW", "D\n10×1\n4,2 kW", "E\n10×2\n3,0 kW"]
    keys = [k for k, _, _ in scenarios_spec]
    cov = [sizing_results[k]["demand_coverage_pct"] for k in keys]
    ens = [sizing_results[k]["e_ens_kwh"] for k in keys]
    curt = [sizing_results[k]["e_curt_kwh"] for k in keys]
    efc66 = [sizing_results[k]["efc_nom_66ah"] for k in keys]
    t_res = [sizing_results[k]["pct_time_at_reserve"] for k in keys]

    fig, axes = plt.subplots(2, 2, figsize=(12, 8.2))
    x = np.arange(len(labels))
    axes[0, 0].bar(x, cov, color=["#047857", "#0F766E", "#D97706", "#B91C1C", "#1D4ED8"])
    axes[0, 0].set_ylim(0, 105)
    axes[0, 0].set_ylabel("Cobertura de demanda [%]")
    axes[0, 0].set_title("Cobertura energética (30 días, Uribia)")
    axes[0, 0].set_xticks(x, labels); axes[0, 0].grid(axis="y", alpha=0.25)

    w = 0.36
    axes[0, 1].bar(x - w / 2, ens, width=w, label="ENS [kWh]", color="#DC2626")
    axes[0, 1].bar(x + w / 2, curt, width=w, label="Vertimiento [kWh]", color="#F59E0B")
    axes[0, 1].set_ylabel("Energía [kWh]")
    axes[0, 1].set_title("Energía no suministrada vs. Vertimiento FV")
    axes[0, 1].set_xticks(x, labels); axes[0, 1].legend(); axes[0, 1].grid(axis="y", alpha=0.25)

    axes[1, 0].bar(x, efc66, color="#3B82F6")
    axes[1, 0].set_ylabel("EFC (base 66 Ah)")
    axes[1, 0].set_title("Ciclos equivalentes EFC_66Ah en 30 días")
    axes[1, 0].set_xticks(x, labels); axes[1, 0].grid(axis="y", alpha=0.25)

    axes[1, 1].bar(x, t_res, color="#6B7280")
    axes[1, 1].set_ylabel("Tiempo en reserva mín. 15 % [%]")
    axes[1, 1].set_title("Fracción de horas en reserva mínima")
    axes[1, 1].set_xticks(x, labels); axes[1, 1].grid(axis="y", alpha=0.25)

    fig.tight_layout()
    fig.savefig(args.out_dir / "sizing_30d_comparison.png", dpi=180)
    plt.close(fig)

    # Figure 2: SoC trajectories for A, C, D, E
    fig, ax = plt.subplots(figsize=(12, 4.5))
    days = np.arange(hrs30) / 24.0
    for k, lbl, col in [
        ("A_10x1_1p5kW", "A: 10×1, 1,5 kW", "#047857"),
        ("C_10x1_3p0kW", "C: 10×1, 3,0 kW", "#D97706"),
        ("D_10x1_4p2kW", "D: 10×1, 4,2 kW", "#B91C1C"),
        ("E_10x2_3p0kW", "E: 10×2, 3,0 kW", "#1D4ED8"),
    ]:
        ax.plot(days, soc_traces[k], label=lbl, lw=1.2, color=col)
    ax.axhline(15.0, ls="--", color="#374151", lw=0.9, label="Reserva mín. (15 %)")
    ax.axhline(90.0, ls=":", color="#374151", lw=0.9, label="Límite sup. (90 %)")
    ax.set_xlabel("Tiempo [días]"); ax.set_ylabel("SoC [%]")
    ax.set_title("Evolución del SoC en los escenarios de dimensionamiento (30 días)")
    ax.legend(ncol=3, fontsize=9); ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(args.out_dir / "sizing_30d_soc_profiles.png", dpi=180)
    plt.close(fig)

    print(json.dumps(out_json, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
