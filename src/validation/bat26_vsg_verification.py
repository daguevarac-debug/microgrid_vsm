"""Independent fixed-strategy verification using the original 15-state vector field."""
from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import minimize_scalar

from validation.run_bat26_vsg_optimization import ROOT, initial, model_for, signals
from validation.run_bat26_vsg_periodic import J, frozen_rhs
from validation.validate_objective2_small_signal_stability import build_state_scales, periodic_residual

OUT = ROOT / "outputs/analysis/bat26_vsg_verification"
PROTOCOL = json.loads((OUT / "protocol.json").read_text())
FAST = np.r_[0:12, 13]
SCALE = np.r_[build_state_scales(12), 5.]
NAMES = ('Vdc', 'i1_a', 'i1_b', 'i1_c', 'vc_a', 'vc_b', 'vc_c',
         'i2_a', 'i2_b', 'i2_c', 'omega', 'theta', 'Vrc')
COLUMNS = ('vdc_V', 'frequency_Hz', 'vac_V', 'i_pack_A', 'i_bus_A', 'p_pcc_W',
           'p_bus_W', 'p_pack_W', 'v_pack_V', 'soc', 'soh', 'saturated',
           'modulation', 'rocof_Hz_s', 'p_ref_eff_W', 'p_pv_W', 'dc_balance_W')
PHASE = np.outer(np.ones(3), np.ones(3))/3
BALANCED = np.eye(3) - PHASE


def write_json(path, data):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, indent=2, allow_nan=False, default=lambda v: v.item()) + '\n')
    tmp.replace(path)


def rotating_rhs(model, speed, freeze=False):
    """x_abc = R(speed*t) u_abc, theta_abs = theta_rel + speed*t."""
    rhs = frozen_rhs(model) if freeze else model.system_dynamics

    def evaluate(t, u):
        du = np.asarray(rhs(t, u))
        du[1:10] -= (speed * (u[1:10].reshape(3, 3) @ J.T)).ravel()
        du[11] -= speed
        return du

    return evaluate


def physical_states(u, t, speed):
    angle = speed * t
    y = u.copy()
    for a in (1, 4, 7):
        v = u[a:a+3]
        y[a:a+3] = PHASE @ v + np.cos(angle)*(BALANCED @ v) + np.sin(angle)*(J @ v)
    y[11] += angle
    return y


def bounds_margins(a):
    b = PROTOCOL['bounds']
    def low(key, col):
        return float(a[:, col].min() - b[key])
    def high(key, col):
        return float(b[key] - a[:, col].max())
    def absolute(key, col):
        return float(b[key] - np.abs(a[:, col]).max())
    return {'vdc_low_V': low('vdc_min_V', 0), 'vdc_high_V': high('vdc_max_V', 0),
            'vac_low_V': low('vac_min_V', 2), 'vac_high_V': high('vac_max_V', 2),
            'soc_low': low('soc_min', 9), 'soc_high': high('soc_max', 9),
            'soh_low': low('soh_min', 10), 'vpack_low_V': low('pack_voltage_min_V', 8),
            'vpack_high_V': high('pack_voltage_max_V', 8),
            'pack_current_A': absolute('pack_current_abs_A', 3),
            'bus_current_A': absolute('bus_current_abs_A', 4),
            'bus_power_W': absolute('bus_power_abs_W', 6),
            'modulation': high('modulation_max', 12),
            'dc_balance_W': float(1e-5 - max(abs(a[:, 16])))}


def orbit(model, s, load, soc, z):
    model.load_profile = lambda t: load
    x, fit, residual = initial(model, dict(s, soc=soc))
    # BLAST snapshot uses fixed Qeff/SoH. z is a passive throughput counter.
    x[14] = z
    period = 2*np.pi/x[10]
    data = dict(root_residual=residual, nfev=fit.nfev, root_message=fit.message,
                load_W=load, state=x.tolist(), period_s=period)
    if not fit.success or residual > 1e-7:
        return dict(data, verdict='BLOCKED', reason='root'), x
    times = np.linspace(0, period, 101)
    sol = solve_ivp(frozen_rhs(model), (0, period), x, t_eval=times, method='DOP853',
                    rtol=2e-10, atol=1e-12, max_step=period/128)
    if not sol.success or sol.t[-1] != period:
        return dict(data, verdict='BLOCKED', reason='orbit integration'), x
    closure = periodic_residual(x[:12], sol.y[:12,-1], SCALE[:12])
    rc = abs(sol.y[13,-1] - x[13])
    a = np.array([signals(model, t, y) for t, y in zip(times, sol.y.T)])
    margins = bounds_margins(a)
    failed = [k for k, v in margins.items() if v < 0]
    if a[:,11].any():
        failed.append('converter_saturation')
    verdict = 'FAIL' if failed else 'PASS'
    if not closure['periodic_enough'] or rc >= 1e-5 or not np.isfinite(a).all():
        verdict = 'BLOCKED'
    return dict(data, verdict=verdict, closure=closure, rc_closure_V=rc, margins=margins,
                failed=failed, mean=dict(zip(COLUMNS, np.trapezoid(a,times,axis=0)/period))), x


def measured_rows(model, times, states):
    # Evaluate the same ports, control and PCC closure as signals(), once per row.
    load = model._load_at_time(0.)
    rows = np.empty((len(times), len(COLUMNS)))
    for i, (t, x) in enumerate(zip(times, states.T)):
        soh = model._bess_soh(x[14])
        port = model._bess_port_exchange(x[0], x[12], x[13], soh)
        ipv, _, c = model._compute_step_control(t, x[0], x[1:4], x[7:10], x[10], x[11],
                        vc=x[4:7], soc_bess=x[12], soh_bess=soh,
                        i_bess_max_available=port['i_bus_limit'],
                        p_bess_dc_max_available=port['p_bus_limit'], p_bess_dc_actual=port['p_bus'])
        *_, v = model.plant.lcl_derivatives_with_rl_load(c.v_inv, x[1:4], x[4:7], x[7:10], load)
        dv = model.plant.dc_link_derivative(ipv, c.idc_inv, i_bess=port['i_bus'])
        rows[i] = (x[0], x[10]/(2*np.pi), np.linalg.norm(v)/np.sqrt(3), port['i_pack'],
                   port['i_bus'], v @ x[7:10], port['p_bus'], port['p_pack'], port['v_pack'],
                   x[12], soh, port['saturated'], c.m_ctrl, c.d_xi_vdc_dt/(2*np.pi),
                   c.p_cmd, x[0]*ipv, x[0]*(ipv - c.idc_inv - model.dcp.Cdc*dv) + port['p_bus'])
    return rows


def dense_ac(sol, model, dt, end):
    load = model._load_at_time(0.)
    ratio = load.l_h/(model.lcl.L2 + load.l_h)
    def voltage(t):
        x = sol.sol(t)
        v = ratio*x[4:7] + (load.r_ohm - ratio*(model.lcl.R2 + load.r_ohm))*x[7:10]
        return np.linalg.norm(v, axis=0)/np.sqrt(3)
    grid = np.linspace(0,end,round(end/dt)+1)
    values = voltage(grid)
    extrema = {}
    for label, sign in [('min', 1), ('max', -1)]:
        i = int(np.argmin(sign*values))
        t = grid[i]
        if 0 < i < len(grid)-1:
            fit = minimize_scalar(lambda t: sign*voltage(t), method='bounded',
                                  bounds=(grid[i-1],grid[i+1]), options={'xatol':1e-12})
            t = fit.x
        extrema[label] = dict(value_V=float(voltage(t)), time_s=float(t))
    return extrema


def recovery_time(t, f):
    b = PROTOCOL['bounds']
    inside = abs(f-60) <= b['frequency_band_Hz']
    edges = np.flatnonzero(np.diff(np.r_[False, inside, False]))
    for first, last in edges.reshape(-1,2):
        if t[first] <= b['recovery_max_s'] and t[last-1]-t[first] >= b['recovery_dwell_s']-1e-12:
            return float(t[first])
    return None


def integrate_step(model, x, horizon):
    def event(t, y):
        return y[0]-201
    event.direction, event.terminal = -1, True
    rhs = rotating_rhs(model, x[10])
    # A fixed Newton preconditioner for Radau. All accepted stages still use the nonlinear RHS.
    f0 = rhs(0.,x)
    jac = np.empty((15,15))
    for j in range(15):
        y = x.copy()
        delta = 1e-7*max(1.,abs(x[j]))
        y[j] += delta
        jac[:,j] = (rhs(0.,y)-f0)/delta
    return solve_ivp(rhs, (0,horizon), x, method='Radau', jac=jac, dense_output=True,
                     events=event, rtol=1e-7, atol=1e-9, max_step=.005)


def dynamic(model, x, scenario, pre, directory):
    h = PROTOCOL['horizon_s']
    model.load_profile = lambda t: scenario['load_post_W']
    sol = integrate_step(model, x, h)
    if not sol.success or sol.t[-1] != h:
        return dict(verdict='BLOCKED', horizon_s=sol.t[-1], event201_s=sol.t_events[0].tolist(),
                    message=sol.message), None
    # All 15 states evolve; retain the 0.5 ms legacy grid plus finer early and late samples.
    t = np.unique(np.round(np.r_[np.linspace(0,.06,2401), np.linspace(0,h,round(h/.00025)+1)],12))
    u = sol.sol(t)
    a = measured_rows(model, t, u)
    np.savez_compressed(directory/'trajectory.npz', time_s=t, states=physical_states(u,t,x[10]).T,
                        signals=a, columns=np.asarray(COLUMNS))
    ac = dense_ac(sol, model, .00005, h)
    coarse = np.searchsorted(t, np.round(np.linspace(0,h,11401),12))
    bounds = PROTOCOL['bounds']
    margins = bounds_margins(a)
    f0, v0 = pre['mean']['frequency_Hz'], pre['mean']['vdc_V']
    fdrop = max(0., f0-min(a[:,1]))
    rec = recovery_time(t, a[:,1])
    margins.update(vac_low_V=ac['min']['value_V']-bounds['vac_min_V'],
                   vac_high_V=bounds['vac_max_V']-ac['max']['value_V'],
                   frequency_drop_Hz=bounds['frequency_drop_Hz']-fdrop,
                   vdc_excursion_V=.05*v0 - max(abs(a[:,0]-v0)),
                   recovery_s=None if rec is None else bounds['recovery_max_s']-rec)
    failed = [k for k,v in margins.items() if v is None or v < 0]
    if np.any(a[:,11]):
        failed.append('converter_saturation')
    if not np.isfinite(a).all():
        return dict(verdict='BLOCKED', reason='nonfinite'), None
    tail = t >= h-.1
    tail_mean = np.trapezoid(a[tail], t[tail], axis=0)/(t[-1]-t[tail][0])
    return dict(verdict='FAIL' if failed else 'PASS', failed=failed, margins=margins,
                horizon_s=sol.t[-1], solver_nfev=sol.nfev, event201_s=sol.t_events[0].tolist(),
                ac_dense=ac, vac_min_legacy_grid_V=float(min(a[coarse,2])),
                recovery_s=rec, frequency_drop_Hz=fdrop, rocof_abs_Hz_s=max(abs(a[:,13])),
                signal_min=dict(zip(COLUMNS,a.min(axis=0))), signal_max=dict(zip(COLUMNS,a.max(axis=0))),
                final_100ms=dict(zip(COLUMNS,tail_mean))), u[:,-1]


def verify(job):
    strategy, s = job
    pair = PROTOCOL['strategies'][strategy]
    directory = OUT / s['id'] / strategy
    directory.mkdir(parents=True,exist_ok=True)
    model = model_for(s,*pair)
    pre,x = orbit(model,s,PROTOCOL['load_pre_W'],s['soc'],0.)
    result = dict(strategy=strategy,scenario=s,parameters=pair,pre=pre)
    if pre['verdict'] == 'PASS':
        step,end = dynamic(model,x,s,pre,directory)
        result['step'] = step
        if end is not None:
            result['post'],_ = orbit(model,s,s['load_post_W'],end[12],end[14])
    write_json(directory/'verification.json',result)
    print(s['id'], strategy, pre['verdict'], result.get('step',{}).get('verdict'),
          result.get('post',{}).get('verdict'), flush=True)


def jobs():
    return [(k,s) for s in PROTOCOL['scenarios'] for k in PROTOCOL['strategies']]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers',type=int,default=2)
    args = parser.parse_args()
    with ProcessPoolExecutor(args.workers) as pool:
        list(pool.map(verify,jobs()))
