"""Freeze gains and check fast-system linearization before pilot runs."""
import json
import numpy as np
from scipy.linalg import expm, null_space
from validation.bat26_pcc_pilot import OUT, PROTOCOL, GAINS, Augmented, J
from validation.validate_objective2_small_signal_stability import period_map_jacobian


def analyze(s,mode,info=None,load_W=3000.):
    if info is None:
        info=json.loads((OUT/f"{s['id']}_{mode}_initial.json").read_text())
    if not info['success']:return {'status':'BLOCKED_ROOT'}
    x=np.array(info['state']);m=Augmented(s,mode)
    m.base.load_profile=lambda t:load_W
    idx=np.r_[0:12,13,15] if mode=='pi' else np.r_[0:12,13]
    scales=np.r_[340.,np.repeat(20.,3),np.repeat(250.,3),np.repeat(20.,3),377.,1.,5.,5.] if mode=='pi' else np.r_[340.,np.repeat(20.,3),np.repeat(250.,3),np.repeat(20.,3),377.,1.,5.]
    def field(q):
        y=x.copy();y[idx]+=q*scales
        return m.rotating(0.,y,x[10],True)[idx]/scales
    one=np.ones(len(idx));zero=np.zeros(len(idx))
    a=period_map_jacobian(field,zero,one,1e-5)
    fine=period_map_jacobian(field,zero,one,5e-6)
    T=info['period_s'];phi=expm(T*a);phi2=expm(T*fine)
    tangent=np.zeros(len(idx))
    for k in (1,4,7):tangent[k:k+3]=J@x[k:k+3]
    tangent[11]=1.;tangent/=scales;tangent/=np.linalg.norm(tangent)
    q=null_space(tangent[None,:]);mu=np.linalg.eigvals(q.T@phi@q);mu2=np.linalg.eigvals(q.T@phi2@q)
    rho=max(abs(mu));rho2=max(abs(mu2))
    def signature(y):
        m.rhs(0.,y,True)
        sig=m.base.integrated_signals(0.,y[:15])
        return (m.controller.last_raw>m.controller.last_applied+1e-8,
                bool(sig['dcdc_saturated']),sig['p_bus']>=0.)
    regimes=set()
    for j in range(len(idx)):
        for direction in (-1.,1.):
            y=x.copy();y[idx[j]]+=direction*1e-5*scales[j];regimes.add(signature(y))
    m.rhs(0.,x,True);raw=m.controller.last_raw;applied=m.controller.last_applied
    return dict(status='PASS' if rho<1 and abs(rho-rho2)<1e-5 and abs(raw-applied)<1e-5 and len(regimes)==1 else 'REVIEW',regimes=[list(r) for r in regimes],rho=float(rho),rho_perturbed=float(rho2),phase_residual=float(np.linalg.norm(phi@tangent-tangent)),raw_V=raw,applied_V=applied,saturated=bool(abs(raw-applied)>1e-6),multipliers=[[z.real,z.imag] for z in mu],generator_eigenvalues=[[z.real,z.imag] for z in np.linalg.eigvals(a)])

if __name__=='__main__':
    results={mode:{s['id']:analyze(s,mode) for s in PROTOCOL['scenarios'][:4]} for mode in ('feedforward','pi')}
    (OUT/'design.json').write_text(json.dumps(dict(gains=GAINS,rationale='Measured current slope from 3 kW nominal bridge drop. PI gain based on near-unity steady-state amplitude gain; intended crossover near 1 rad/s, well below 10 krad/s LCL dynamics. Verify eigenvalues and switching regimes.',cases=results),indent=2)+'\n')
    print(json.dumps(results,indent=2))
