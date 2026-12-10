"""Quasi-static energetic model for the isolated PV + 48x(2s2p) SLB microgrid (BAT26-56 Stage 2B).

Reuses the existing single-diode PV array model (`pv_model.PVArraySingleDiode`),
the 48-module Nissan Leaf pack (`bess.leaf_48module_pack.Leaf48ModulePack`),
the algebraic DC/DC adapter (`bess.dc_dc_adapter.convert_power`), and the
Thevenin 1RC battery parameters (`bess.model.SecondLifeBattery1RC`).

Does NOT couple BLAST-Lite aging, optimize dispatch, or alter dynamic controllers.
PV curtailment and unserved energy (ENS) are idealized energy-balance mechanisms.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Sequence

from bess.dc_dc_adapter import DCDCParameters, DCDCResult, convert_power
from bess.leaf_48module_pack import Leaf48ModulePack
from bess.model import SecondLifeBattery1RC
from config import (
    MICROGRID_PV_ALPHA_ISC_A_PER_C_DEFAULT,
    MICROGRID_PV_ARRAY_PARALLEL_DEFAULT,
    MICROGRID_PV_ARRAY_SERIES_DEFAULT,
    MICROGRID_PV_BETA_VOC_V_PER_C_DEFAULT,
    MICROGRID_PV_DIODE_IDEALITY_DEFAULT,
    MICROGRID_PV_IMP_STC_A_DEFAULT,
    MICROGRID_PV_ISC_STC_A_DEFAULT,
    MICROGRID_PV_NS_CELLS_DEFAULT,
    MICROGRID_PV_RS_OHM_DEFAULT,
    MICROGRID_PV_RSH_OHM_DEFAULT,
    MICROGRID_PV_VMP_STC_V_DEFAULT,
    MICROGRID_PV_VOC_STC_V_DEFAULT,
)
from pv_model import (
    PVArrayParams,
    PVArraySingleDiode,
    PVModuleParams,
    build_longi_500m_datasheet_consistent_array,
)


@dataclass(frozen=True)
class QuasiStaticConfig:
    vdc_ref_v: float = 340.0
    eta_inv: float = 0.97
    eta_discharge: float = 0.95
    eta_charge: float = 0.95
    q_nom_ref_ah: float = 66.0
    q_eff_ah: float = 44.1
    soc_init: float = 0.60
    soc_min: float = 0.10
    soc_res: float = 0.15
    soc_max: float = 0.90
    noct_c: float = 45.0  # LONGi LR7-54HJD-500M datasheet rev. BGV02 (20/08/2025): 45 +/- 2 C
    pv_mode: str = "datasheet_consistent"
    pv_strings_parallel: int = 1
    unit_discharge_max_a: float = 10.0
    unit_charge_max_a: float = 10.0
    bus_current_max_a: float = 20.0
    bus_power_max_w: float = 5000.0
    r0_nominal_ohm: float = 0.000970

    def __post_init__(self) -> None:
        if not 0 < self.eta_inv <= 1:
            raise ValueError("eta_inv must be in (0, 1]")
        if not 0 <= self.soc_min <= self.soc_res < self.soc_max <= 1:
            raise ValueError("SoC bounds must satisfy 0 <= soc_min <= soc_res < soc_max <= 1")
        if not self.soc_res <= self.soc_init <= self.soc_max:
            raise ValueError("soc_init must lie within [soc_res, soc_max]")
        if self.q_eff_ah <= 0 or self.q_nom_ref_ah <= 0:
            raise ValueError("capacities must be positive")
        if self.pv_mode not in ("datasheet_consistent", "historical"):
            raise ValueError(f"Unsupported pv_mode: {self.pv_mode!r}")
        if self.pv_strings_parallel < 1:
            raise ValueError("pv_strings_parallel must be >= 1")


def build_default_pv_array(
    pv_mode: str = "historical",
    *,
    strings_in_parallel: int = MICROGRID_PV_ARRAY_PARALLEL_DEFAULT,
) -> PVArraySingleDiode:
    """Instantiate the repository's LONGi LR7-54HJD-500M 10xNp PV array."""
    if pv_mode == "datasheet_consistent":
        return build_longi_500m_datasheet_consistent_array(
            modules_in_series=MICROGRID_PV_ARRAY_SERIES_DEFAULT,
            strings_in_parallel=strings_in_parallel,
        )
    module = PVModuleParams(
        voc_stc=MICROGRID_PV_VOC_STC_V_DEFAULT,
        isc_stc=MICROGRID_PV_ISC_STC_A_DEFAULT,
        vmp_stc=MICROGRID_PV_VMP_STC_V_DEFAULT,
        imp_stc=MICROGRID_PV_IMP_STC_A_DEFAULT,
        ns_cells=MICROGRID_PV_NS_CELLS_DEFAULT,
        alpha_isc=MICROGRID_PV_ALPHA_ISC_A_PER_C_DEFAULT,
        beta_voc=MICROGRID_PV_BETA_VOC_V_PER_C_DEFAULT,
        n=MICROGRID_PV_DIODE_IDEALITY_DEFAULT,
        rs=MICROGRID_PV_RS_OHM_DEFAULT,
        rsh=MICROGRID_PV_RSH_OHM_DEFAULT,
    )
    return PVArraySingleDiode(
        PVArrayParams(
            module=module,
            modules_in_series=MICROGRID_PV_ARRAY_SERIES_DEFAULT,
            strings_in_parallel=MICROGRID_PV_ARRAY_PARALLEL_DEFAULT,
        ),
        thermal_mode="historical",
    )


def pv_cell_temperature_noct(ghi_w_m2: float, t_amb_c: float, noct_c: float = 45.0) -> float:
    """Standard NOCT PV cell temperature [C] from horizontal GHI [W/m^2] and T_amb [C]."""
    if ghi_w_m2 < 0:
        raise ValueError("ghi_w_m2 must be non-negative")
    return float(t_amb_c + ((noct_c - 20.0) / 800.0) * ghi_w_m2)


def step_quasistatic_microgrid(
    *,
    ghi_w_m2: float,
    t_amb_c: float,
    p_load_w: float,
    dt_s: float,
    soc: float,
    vrc_v: float,
    cfg: QuasiStaticConfig,
    pv: PVArraySingleDiode,
    bess: SecondLifeBattery1RC,
    dcdc_params: DCDCParameters,
) -> dict[str, float | str | bool]:
    """Execute one quasi-static step with pre-bounded SoC current and ZOH 1RC update."""
    if dt_s <= 0:
        raise ValueError("dt_s must be positive")
    if p_load_w < 0 or ghi_w_m2 < 0:
        raise ValueError("p_load_w and ghi_w_m2 must be non-negative")

    # 1. PV generation at fixed Vdc_ref (no ideal MPPT assumed)
    t_cell_pv = pv_cell_temperature_noct(ghi_w_m2, t_amb_c, cfg.noct_c)
    if ghi_w_m2 == 0.0:
        i_pv_a = 0.0
    else:
        i_pv_a = float(pv.ipv_from_vpv(cfg.vdc_ref_v, ghi_w_m2, t_cell_pv))
    p_pv_avail_w = cfg.vdc_ref_v * i_pv_a

    # 2. DC-side load demand and net balance
    p_inv_dc_req_w = p_load_w / cfg.eta_inv
    p_net_dc_w = p_pv_avail_w - p_inv_dc_req_w

    # 3. Pre-step SoC-bounded unit current limits (prevents crossing [soc_res, soc_max] without clipping)
    i_dis_soc_limit_a = (3600.0 * cfg.q_eff_ah * max(0.0, soc - cfg.soc_res)) / dt_s
    i_chg_soc_limit_a = (3600.0 * cfg.q_eff_ah * max(0.0, cfg.soc_max - soc)) / dt_s
    unit_dis_avail_a = min(cfg.unit_discharge_max_a, i_dis_soc_limit_a)
    unit_chg_avail_a = min(cfg.unit_charge_max_a, i_chg_soc_limit_a)

    # 4. Algebraic pack-bus request
    if p_net_dc_w >= 0.0:
        bus_req_w = -min(p_net_dc_w, cfg.bus_power_max_w)
    else:
        bus_req_w = min(-p_net_dc_w, cfg.bus_power_max_w)

    soh_const = cfg.q_eff_ah / cfg.q_nom_ref_ah
    res: DCDCResult = convert_power(
        parameters=dcdc_params,
        bus_power_request_w=bus_req_w,
        bus_voltage_v=cfg.vdc_ref_v,
        ocv_v=float(bess.ocv(soc)),
        vrc_v=vrc_v,
        r0_ohm=float(bess.r0(soh_const)),
        soc=soc,
        soc_min=cfg.soc_res,
        soc_max=cfg.soc_max,
        unit_discharge_available_a=unit_dis_avail_a,
        unit_charge_available_a=unit_chg_avail_a,
    )

    # 5. Exact energy balance on DC bus and AC side
    if p_net_dc_w >= 0.0:
        # res.bus_power_w <= 0 (charging)
        p_curt_w = max(0.0, p_net_dc_w + res.bus_power_w)
        p_dc_to_inv_w = p_inv_dc_req_w
        p_supplied_ac_w = p_load_w
        p_ens_w = 0.0
    else:
        p_curt_w = 0.0
        p_dc_to_inv_w = min(p_inv_dc_req_w, p_pv_avail_w + max(0.0, res.bus_power_w))
        p_supplied_ac_w = cfg.eta_inv * p_dc_to_inv_w
        p_ens_w = max(0.0, p_load_w - p_supplied_ac_w)

    p_loss_inv_w = p_dc_to_inv_w - p_supplied_ac_w

    # 6. Exact coulomb-counting SoC update & stable ZOH exponential 1RC V_rc update
    i_u = float(res.unit_current_a)
    soc_next = soc - (i_u * dt_s) / (3600.0 * cfg.q_eff_ah)
    r1_val = float(bess.r1(soc))
    c1_val = float(bess.c1(soc))
    tau_s = r1_val * c1_val
    exp_f = math.exp(-dt_s / tau_s)
    vrc_next = vrc_v * exp_f + i_u * r1_val * (1.0 - exp_f)
    r0_val = float(bess.r0(soh_const))
    v_unit_start_v = float(res.unit_voltage_v)
    v_unit_end_v = float(bess.ocv(soc_next)) - vrc_next - r0_val * i_u

    return {
        "t_cell_pv_c": t_cell_pv,
        "p_pv_avail_w": p_pv_avail_w,
        "p_load_w": p_load_w,
        "p_supplied_ac_w": p_supplied_ac_w,
        "p_ens_w": p_ens_w,
        "p_curt_w": p_curt_w,
        "p_dc_to_inv_w": p_dc_to_inv_w,
        "p_loss_inv_w": p_loss_inv_w,
        "p_bus_w": float(res.bus_power_w),
        "p_bank_w": float(res.bank_power_w),
        "p_loss_dcdc_w": float(res.loss_power_w),
        "i_bus_a": float(res.bus_current_a),
        "i_unit_a": i_u,
        "v_unit_v": v_unit_start_v,
        "v_unit_end_v": v_unit_end_v,
        "soc_before": soc,
        "soc_after": soc_next,
        "vrc_after_v": vrc_next,
        "dcdc_saturated": bool(res.saturated),
        "protection_status": res.protection_status,
    }


def simulate_quasistatic_series(
    *,
    ghi_series_w_m2: Sequence[float],
    t_amb_series_c: Sequence[float],
    p_load_series_w: Sequence[float],
    dt_s: float,
    cfg: QuasiStaticConfig | None = None,
) -> tuple[list[dict[str, float | str | bool]], dict[str, float]]:
    """Run a quasi-static time series and return per-step rows plus summary totals."""
    n = len(ghi_series_w_m2)
    if n == 0 or len(t_amb_series_c) != n or len(p_load_series_w) != n:
        raise ValueError("all input series must be non-empty and have equal length")

    cfg = cfg or QuasiStaticConfig()
    pv = build_default_pv_array(cfg.pv_mode, strings_in_parallel=cfg.pv_strings_parallel)
    bess = SecondLifeBattery1RC(
        r0_nominal_ohm=cfg.r0_nominal_ohm,
        q_nom_ref_ah=cfg.q_nom_ref_ah,
        q_init_case_ah=cfg.q_eff_ah,
        r0_soh_sensitivity=1.0,
        soc_initial=cfg.soc_init,
        soc_min=cfg.soc_min,
        soc_max=cfg.soc_max,
    )
    pack = Leaf48ModulePack()
    dcdc_params = pack.converter_parameters(
        eta_discharge=cfg.eta_discharge,
        eta_charge=cfg.eta_charge,
        unit_discharge_max_a=cfg.unit_discharge_max_a,
        unit_charge_max_a=cfg.unit_charge_max_a,
        bus_current_max_a=cfg.bus_current_max_a,
        bus_power_max_w=cfg.bus_power_max_w,
    )

    soc = cfg.soc_init
    vrc = 0.0
    rows: list[dict[str, float | str | bool]] = []
    throughput_ah = 0.0
    dt_h = dt_s / 3600.0

    for k in range(n):
        step = step_quasistatic_microgrid(
            ghi_w_m2=float(ghi_series_w_m2[k]),
            t_amb_c=float(t_amb_series_c[k]),
            p_load_w=float(p_load_series_w[k]),
            dt_s=dt_s,
            soc=soc,
            vrc_v=vrc,
            cfg=cfg,
            pv=pv,
            bess=bess,
            dcdc_params=dcdc_params,
        )
        throughput_ah += abs(float(step["i_unit_a"])) * dt_h
        step["step"] = k
        step["throughput_abs_ah"] = throughput_ah
        rows.append(step)
        soc = float(step["soc_after"])
        vrc = float(step["vrc_after_v"])

    e_pv_avail_kwh = sum(float(r["p_pv_avail_w"]) for r in rows) * dt_h / 1000.0
    e_load_kwh = sum(float(r["p_load_w"]) for r in rows) * dt_h / 1000.0
    e_supplied_kwh = sum(float(r["p_supplied_ac_w"]) for r in rows) * dt_h / 1000.0
    e_ens_kwh = sum(float(r["p_ens_w"]) for r in rows) * dt_h / 1000.0
    e_curt_kwh = sum(float(r["p_curt_w"]) for r in rows) * dt_h / 1000.0
    e_loss_inv_kwh = sum(float(r["p_loss_inv_w"]) for r in rows) * dt_h / 1000.0
    e_loss_dcdc_kwh = sum(float(r["p_loss_dcdc_w"]) for r in rows) * dt_h / 1000.0
    e_bus_net_kwh = sum(float(r["p_bus_w"]) for r in rows) * dt_h / 1000.0
    e_bank_net_kwh = sum(float(r["p_bank_w"]) for r in rows) * dt_h / 1000.0

    v_all = [float(r["v_unit_v"]) for r in rows] + [float(r["v_unit_end_v"]) for r in rows]
    v_viol = sum(
        1 for r in rows
        if not (2.50 - 1e-9 <= float(r["v_unit_v"]) <= 4.15 + 1e-9)
        or not (2.50 - 1e-9 <= float(r["v_unit_end_v"]) <= 4.15 + 1e-9)
    )
    reserve_steps = sum(1 for r in rows if float(r["soc_after"]) <= cfg.soc_res + 1e-9)
    sat_steps = sum(1 for r in rows if bool(r["dcdc_saturated"]))

    summary = {
        "steps": float(n),
        "dt_s": float(dt_s),
        "e_pv_avail_kwh": e_pv_avail_kwh,
        "e_load_kwh": e_load_kwh,
        "e_supplied_kwh": e_supplied_kwh,
        "demand_coverage_pct": 100.0 * e_supplied_kwh / e_load_kwh if e_load_kwh > 0 else 100.0,
        "e_ens_kwh": e_ens_kwh,
        "e_curt_kwh": e_curt_kwh,
        "e_loss_inv_kwh": e_loss_inv_kwh,
        "e_loss_dcdc_kwh": e_loss_dcdc_kwh,
        "e_bus_net_kwh": e_bus_net_kwh,
        "e_bank_net_kwh": e_bank_net_kwh,
        "dc_balance_residual_kwh": e_pv_avail_kwh + e_bus_net_kwh - (e_supplied_kwh + e_loss_inv_kwh + e_curt_kwh),
        "ac_balance_residual_kwh": e_load_kwh - (e_supplied_kwh + e_ens_kwh),
        "soc_init": cfg.soc_init,
        "soc_final": soc,
        "soc_min_observed": min(float(r["soc_after"]) for r in rows),
        "soc_max_observed": max(float(r["soc_after"]) for r in rows),
        "pct_time_at_reserve": 100.0 * reserve_steps / n,
        "dcdc_saturated_steps": float(sat_steps),
        "max_abs_i_unit_a": max(abs(float(r["i_unit_a"])) for r in rows),
        "max_abs_i_bus_a": max(abs(float(r["i_bus_a"])) for r in rows),
        "min_v_unit_v": min(v_all),
        "max_v_unit_v": max(v_all),
        "voltage_envelope_violations": float(v_viol),
        "throughput_abs_ah": throughput_ah,
        "efc_ini_44_1ah": throughput_ah / (2.0 * cfg.q_eff_ah),
        "efc_eff": throughput_ah / (2.0 * cfg.q_eff_ah),
        "efc_nom_66ah": throughput_ah / (2.0 * cfg.q_nom_ref_ah),
    }
    return rows, summary
