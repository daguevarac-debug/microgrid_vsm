"""Operational coupling between quasi-static PV-SLB energy model and BLAST-Lite 1.1.0 (BAT26-56 Stage 2C).

Integrates daily continuous windows (SoC, temperature, absolute timestamps) into a single
persistent Lmo_Gr_NissanLeaf66Ah_2ndLife_Battery instance without resetting internal
states or double-counting window endpoints. Linear z_deg degradation is NOT applied.
"""
from __future__ import annotations

import math
from typing import Sequence

import numpy as np

from bess.aging_capacity import CapacitySnapshot
from bess.dc_dc_adapter import convert_power
from bess.leaf_48module_pack import Leaf48ModulePack
from bess.model import SecondLifeBattery1RC
from quasistatic_microgrid import (
    QuasiStaticConfig,
    build_default_pv_array,
    step_quasistatic_microgrid,
)
from validation.run_bat26_45_multicycle import _verify_original_blast


def run_coupled_blast_campaign(
    *,
    days: int,
    ghi_hourly_w_m2: Sequence[float],
    t_amb_hourly_c: Sequence[float],
    p_load_hourly_w: Sequence[float],
    t_bess_hourly_c: Sequence[float],
    soc_res: float = 0.15,
    dt_s: float = 300.0,
    degradable: bool = True,
    soc_init: float = 0.60,
    q_init_case_ah: float = 44.1,
    q_nom_ref_ah: float = 66.0,
) -> tuple[list[dict], dict]:
    """Run a multi-day operational campaign coupled daily to BLAST-Lite 1.1.0."""
    if days < 1 or len(ghi_hourly_w_m2) < days * 24:
        raise ValueError("insufficient hourly input length for requested days")
    if int(3600) % int(dt_s) != 0:
        raise ValueError("dt_s must evenly divide 3600 s")

    Battery, audited_hashes = _verify_original_blast()
    blast_model = Battery()
    q0_blast = float(blast_model.outputs["q"][-1])
    assert q0_blast == 1.0

    sub = int(3600 // int(dt_s))
    steps_per_day = 24 * sub
    dt_h = dt_s / 3600.0

    pv = build_default_pv_array("datasheet_consistent", strings_in_parallel=1)
    pack = Leaf48ModulePack()

    soc = soc_init
    vrc = 0.0
    q_curr_blast = q0_blast
    throughput_abs_ah = 0.0
    efc_eff_cum = 0.0

    daily_rows: list[dict] = []
    tot_pv = tot_load = tot_sup = tot_ens = tot_curt = 0.0
    tot_loss_inv = tot_loss_dcdc = tot_bus_net = tot_bank_net = 0.0
    max_abs_i_unit = 0.0
    min_v_unit = 999.0
    max_v_unit = 0.0
    v_violations = 0
    reserve_steps = 0
    sat_steps = 0
    total_steps = days * steps_per_day

    for d in range(days):
        snap = CapacitySnapshot(
            q_nom_ref_ah,
            q_init_case_ah,
            (q_curr_blast / q0_blast) if degradable else 1.0,
        )
        q_eff_day = snap.q_eff_ah
        cfg = QuasiStaticConfig(
            q_nom_ref_ah=q_nom_ref_ah,
            q_eff_ah=q_eff_day,
            soc_init=soc_init,
            soc_min=0.10,
            soc_res=soc_res,
            soc_max=0.90,
            pv_mode="datasheet_consistent",
            pv_strings_parallel=1,
        )
        bess = SecondLifeBattery1RC(
            r0_nominal_ohm=cfg.r0_nominal_ohm,
            q_nom_ref_ah=q_nom_ref_ah,
            q_init_case_ah=q_eff_day,
            r0_soh_sensitivity=1.0,
            soc_initial=soc_init,
            soc_min=0.10,
            soc_max=0.90,
        )
        dcdc_params = pack.converter_parameters(
            eta_discharge=cfg.eta_discharge,
            eta_charge=cfg.eta_charge,
            unit_discharge_max_a=cfg.unit_discharge_max_a,
            unit_charge_max_a=cfg.unit_charge_max_a,
            bus_current_max_a=cfg.bus_current_max_a,
            bus_power_max_w=cfg.bus_power_max_w,
        )

        # Build continuous boundary-shared vectors of length steps_per_day + 1
        t_vec = np.linspace(d * 86400.0, (d + 1) * 86400.0, steps_per_day + 1)
        soc_vec = np.empty(steps_per_day + 1, dtype=float)
        temp_vec = np.empty(steps_per_day + 1, dtype=float)
        soc_vec[0] = soc

        d_pv = d_load = d_sup = d_ens = d_curt = d_linv = d_ldcdc = d_bus = 0.0
        for s_idx in range(steps_per_day):
            hr_idx = d * 24 + (s_idx // sub)
            temp_vec[s_idx] = float(t_bess_hourly_c[hr_idx])
            step = step_quasistatic_microgrid(
                ghi_w_m2=float(ghi_hourly_w_m2[hr_idx]),
                t_amb_c=float(t_amb_hourly_c[hr_idx]),
                p_load_w=float(p_load_hourly_w[hr_idx]),
                dt_s=dt_s,
                soc=soc,
                vrc_v=vrc,
                cfg=cfg,
                pv=pv,
                bess=bess,
                dcdc_params=dcdc_params,
            )
            i_u = float(step["i_unit_a"])
            d_ah = abs(i_u) * dt_h
            throughput_abs_ah += d_ah
            efc_eff_cum += d_ah / (2.0 * q_eff_day)

            soc = float(step["soc_after"])
            vrc = float(step["vrc_after_v"])
            soc_vec[s_idx + 1] = soc

            d_pv += float(step["p_pv_avail_w"]) * dt_h / 1000.0
            d_load += float(step["p_load_w"]) * dt_h / 1000.0
            d_sup += float(step["p_supplied_ac_w"]) * dt_h / 1000.0
            d_ens += float(step["p_ens_w"]) * dt_h / 1000.0
            d_curt += float(step["p_curt_w"]) * dt_h / 1000.0
            d_linv += float(step["p_loss_inv_w"]) * dt_h / 1000.0
            d_ldcdc += float(step["p_loss_dcdc_w"]) * dt_h / 1000.0
            d_bus += float(step["p_bus_w"]) * dt_h / 1000.0
            tot_bank_net += float(step["p_bank_w"]) * dt_h / 1000.0

            max_abs_i_unit = max(max_abs_i_unit, abs(i_u))
            v_s, v_e = float(step["v_unit_v"]), float(step["v_unit_end_v"])
            min_v_unit = min(min_v_unit, v_s, v_e)
            max_v_unit = max(max_v_unit, v_s, v_e)
            if not (2.50 - 1e-9 <= v_s <= 4.15 + 1e-9) or not (2.50 - 1e-9 <= v_e <= 4.15 + 1e-9):
                v_violations += 1
            if soc <= soc_res + 1e-9:
                reserve_steps += 1
            if bool(step["dcdc_saturated"]):
                sat_steps += 1

        # Boundary temperature matches next day's first sample for continuity
        next_hr_idx = min((d + 1) * 24, len(t_bess_hourly_c) - 1)
        temp_vec[-1] = float(t_bess_hourly_c[next_hr_idx])

        blast_model.update_battery_state(t_vec, soc_vec, temp_vec)
        q_curr_blast = float(blast_model.outputs["q"][-1])
        snap_after = CapacitySnapshot(
            q_nom_ref_ah,
            q_init_case_ah,
            (q_curr_blast / q0_blast) if degradable else 1.0,
        )

        tot_pv += d_pv; tot_load += d_load; tot_sup += d_sup; tot_ens += d_ens
        tot_curt += d_curt; tot_loss_inv += d_linv; tot_loss_dcdc += d_ldcdc; tot_bus_net += d_bus

        daily_rows.append({
            "day": d + 1,
            "q_eff_day_ah": q_eff_day,
            "q_eff_after_ah": snap_after.q_eff_ah,
            "soh_after_pct": snap_after.soh * 100.0,
            "q_blast": q_curr_blast,
            "qLoss_t": float(blast_model.states["qLoss_t"][-1]),
            "qLoss_EFC": float(blast_model.states["qLoss_EFC"][-1]),
            "t_bess_mean_c": float(np.mean(temp_vec[:-1])),
            "soc_end": soc,
            "throughput_abs_ah": throughput_abs_ah,
            "efc_eff": efc_eff_cum,
            "efc_ini_44_1ah": throughput_abs_ah / (2.0 * q_init_case_ah),
            "efc_nom_66ah": throughput_abs_ah / (2.0 * q_nom_ref_ah),
            "efc_blast_internal": float(blast_model.stressors["efc"][-1]),
            "e_pv_avail_kwh": d_pv,
            "e_load_kwh": d_load,
            "e_supplied_kwh": d_sup,
            "e_ens_kwh": d_ens,
            "e_curt_kwh": d_curt,
        })

    last = daily_rows[-1]
    summary = {
        "days": days,
        "dt_s": dt_s,
        "degradable": degradable,
        "soc_res": soc_res,
        "blast_hashes": audited_hashes,
        "soh_init_pct": (q_init_case_ah / q_nom_ref_ah) * 100.0,
        "soh_final_pct": last["soh_after_pct"],
        "delta_soh_pp": last["soh_after_pct"] - (q_init_case_ah / q_nom_ref_ah) * 100.0,
        "q_eff_final_ah": last["q_eff_after_ah"],
        "qLoss_t_final": last["qLoss_t"],
        "qLoss_EFC_final": last["qLoss_EFC"],
        "t_bess_mean_c": float(np.mean([r["t_bess_mean_c"] for r in daily_rows])),
        "e_pv_avail_kwh": tot_pv,
        "e_load_kwh": tot_load,
        "e_supplied_kwh": tot_sup,
        "demand_coverage_pct": 100.0 * tot_sup / tot_load if tot_load > 0 else 100.0,
        "e_ens_kwh": tot_ens,
        "e_curt_kwh": tot_curt,
        "e_loss_inv_kwh": tot_loss_inv,
        "e_loss_dcdc_kwh": tot_loss_dcdc,
        "e_bus_net_kwh": tot_bus_net,
        "e_bank_net_kwh": tot_bank_net,
        "dc_balance_residual_kwh": tot_pv + tot_bus_net - (tot_sup + tot_loss_inv + tot_curt),
        "ac_balance_residual_kwh": tot_load - (tot_sup + tot_ens),
        "soc_final": soc,
        "pct_time_at_reserve": 100.0 * reserve_steps / total_steps,
        "dcdc_saturated_steps": sat_steps,
        "max_abs_i_unit_a": max_abs_i_unit,
        "min_v_unit_v": min_v_unit,
        "max_v_unit_v": max_v_unit,
        "voltage_envelope_violations": v_violations,
        "throughput_abs_ah": throughput_abs_ah,
        "efc_eff": efc_eff_cum,
        "efc_ini_44_1ah": last["efc_ini_44_1ah"],
        "efc_nom_66ah": last["efc_nom_66ah"],
        "efc_blast_internal": last["efc_blast_internal"],
    }
    return daily_rows, summary
