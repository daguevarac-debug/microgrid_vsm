"""Fixed-time maps for the 13 fast states of a balanced VSG relative equilibrium."""
from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from scipy.integrate import solve_ivp
from scipy.linalg import expm, null_space
from scipy.optimize import linear_sum_assignment

from validation.bat26_vsg_verification import (
    FAST, NAMES, OUT, PROTOCOL, SCALE, J, jobs, model_for, rotating_rhs, write_json,
)
from validation.validate_objective2_small_signal_stability import modal_values, period_map_jacobian


def phase_tangent(x):
    v = np.zeros(13)
    for i in (1,4,7):
        v[i:i+3] = J @ x[i:i+3]
    v[11] = 1.
    v /= SCALE
    return v/np.linalg.norm(v)


def local_map(model, state, period):
    """Dimensionless displacement about the phase-anchored orbit, stationary in this frame."""
    rhs = rotating_rhs(model,state[10],freeze=True)
    def field(q):
        y = state.copy()
        y[FAST] += q*SCALE
        return rhs(0.,y)[FAST]/SCALE
    zero, ones = np.zeros(13), np.ones(13)
    a = period_map_jacobian(field,zero,ones,1e-5)
    a_fine = period_map_jacobian(field,zero,ones,5e-6)
    return field,a_fine,expm(period*a_fine),expm(period*a)


def nonlinear_period_map(field, a, period, steps):
    """Exponential midpoint (ETD2) with the stiff linear part integrated exactly.

    e^(hA), h*phi1 and h*phi2 obtained together without inverting singular A.
    Per-step nonlinear terms use the complete original fast field.
    """
    n = len(a)
    block = np.zeros((3*n,3*n))
    block[:n,:n] = a
    block[:n,n:2*n] = block[n:2*n,2*n:] = np.eye(n)
    h = period/steps
    prop = expm(h*block)
    e, p1, p2 = prop[:n,:n], prop[:n,n:2*n], prop[:n,2*n:]/h
    def advance(q):
        for _ in range(steps):
            g = field(q)-a@q
            pred = e@q + p1@g
            q = pred + p2@(field(pred)-a@pred-g)
        return q
    return advance


def transverse(matrix, tangent):
    # The quotient by time translation is well defined even with another unit multiplier.
    basis = null_space(tangent[None,:])
    return np.linalg.eig(basis.T @ matrix @ basis)[0]


def matched_error(ref, perturbed):
    i,j = linear_sum_assignment(abs(ref[:,None]-perturbed[None,:]))
    return float(max(abs(ref[i]-perturbed[j])))


def signature(model,x):
    q = model.integrated_signals(0.,x)
    model.system_dynamics(0.,x)
    return (q['dcdc_protection_status'], bool(q['dcdc_saturated']),
            bool(q['p_bus']>0), bool(model._last_p_cmd < PROTOCOL['p_ref_W']-1e-8),
            bool(model._last_m_ctrl >= model.controller.m_base-1e-10),
            bool(model._last_p_bridge > 0))


def solve_point(model,op,directory,stage):
    x,period = np.asarray(op['state']),op['period_s']
    model.load_profile = lambda t: op['load_W']
    field,a,reference,jac_check = local_map(model,x,period)
    zero,ones = np.zeros(13),np.ones(13)
    tangent = phase_tangent(x)
    # Vary the nonlinear map perturbation and integration resolution independently.
    maps = {}
    for label,steps,eps in [('base',12,2e-5),('epsilon',12,1e-5),('step',24,1e-5)]:
        phi = nonlinear_period_map(field,a,period,steps)
        maps[label] = period_map_jacobian(phi,zero,ones,eps)
    # Independent adaptive integration of the full tangent flow, two tolerance levels.
    flows = {}
    for label,rtol,atol in [('coarse',2e-7,2e-9),('fine',2e-10,2e-12)]:
        sol = solve_ivp(lambda t,y:(a @ y.reshape(13,13)).ravel(), (0.,period),
                        np.eye(13).ravel(),method='DOP853',rtol=rtol,atol=atol)
        if not sol.success or sol.t[-1] != period:
            return dict(verdict='BLOCKED',reason=sol.message)
        flows[label] = sol.y[:,-1].reshape(13,13)
    all_maps = dict(reference=reference,local_jacobian_check=jac_check,**maps,**flows)
    np.savez_compressed(directory/(stage+'_monodromy.npz'),**all_maps,scales=SCALE,
                        phase_tangent=tangent,rotating_generator=a,indices=FAST)
    eig,vec = np.linalg.eig(reference)
    overlap = abs(tangent @ vec)/np.linalg.norm(vec,axis=0)
    neutral = int(np.argmax(overlap))
    other = transverse(reference,tangent)
    rho = max(abs(other))
    errors = {k:dict(matrix_inf=np.linalg.norm(v-reference,np.inf),
                     eig_max=matched_error(eig,np.linalg.eigvals(v)),
                     rho_delta=abs(max(abs(transverse(v,tangent)))-rho))
              for k,v in all_maps.items()}
    neutral_error = np.linalg.norm(reference@tangent-tangent)
    regimes = {signature(model,x)}
    for j in range(len(FAST)):
        for sign in (-1.,1.):
            y = x.copy()
            y[FAST[j]] += sign*2e-5*SCALE[j]
            regimes.add(signature(model,y))
    reasons = []
    if len(regimes)>1:
        reasons.append('perturbation crosses a control or converter regime')
    if neutral_error>1e-6 or overlap[neutral]<.99 or abs(eig[neutral]-1)>1e-6:
        reasons.append('unresolved phase tangent')
    spread = max(v['rho_delta'] for v in errors.values())
    if abs(1-rho)<=max(1e-7,5*spread):
        reasons.append('transverse unit-circle margin unresolved')
    if max(v['eig_max'] for v in errors.values())>5e-4:
        reasons.append('inconsistent spectra')
    modes = []
    for i in np.argsort(-abs(eig)):
        mu = eig[i]
        order = np.argsort(-abs(vec[:,i]))[:3]
        modes.append(dict(mu_real=mu.real,mu_imag=mu.imag,modulus=abs(mu),
                          phase=bool(i==neutral),tangent_overlap=overlap[i],
                          dominant_states='/'.join(NAMES[j] for j in order),
                          **modal_values(mu,period)))
    return dict(verdict='REVIEW' if reasons else ('PASS' if rho<1 else 'FAIL'),
                reasons=reasons,period_s=period,rho_transverse=rho,margin=1-rho,
                max_exponent_per_s=np.log(rho)/period,phase_residual=neutral_error,
                phase_overlap=overlap[neutral],regimes=[list(q) for q in sorted(regimes)],
                sensitivity=errors,modes=modes)


def analyze(job):
    strategy,s = job
    directory = OUT/s['id']/strategy
    verification = json.loads((directory/'verification.json').read_text())
    model = model_for(s,*PROTOCOL['strategies'][strategy])
    result = {}
    for stage in ('pre','post'):
        op = verification.get(stage)
        if op and op['verdict']=='PASS':
            result[stage] = solve_point(model,op,directory,stage)
        else:
            result[stage] = dict(verdict='BLOCKED',reason='missing or inadmissible orbit')
    write_json(directory/'floquet.json',result)
    print(s['id'],strategy,[(p,v['verdict']) for p,v in result.items()],flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers',type=int,default=2)
    parser.add_argument('--available',action='store_true',help='Analyze completed trajectories only')
    args=parser.parse_args()
    work=jobs()
    if args.available:
        work=[(k,s) for k,s in work if (OUT/s['id']/k/'verification.json').exists()
              and not (OUT/s['id']/k/'floquet.json').exists()]
    with ProcessPoolExecutor(args.workers) as pool:
        list(pool.map(analyze,work))
