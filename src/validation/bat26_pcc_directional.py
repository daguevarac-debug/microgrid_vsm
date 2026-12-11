"""Compare nonlinear period map directional derivatives to monodromy on critical points."""
import json
import numpy as np
from scipy.linalg import expm
from validation.bat26_pcc_pilot import Augmented
from validation.bat26_vsg_fast_floquet import nonlinear_period_map
from validation.validate_objective2_small_signal_stability import period_map_jacobian
from validation.bat26_pcc_final import OUT, SCENARIOS
from validation.bat26_vsg_verification import write_json


def check(s,mode,stage,rec):
    op=rec['initial_orbit'] if stage=='pre' else rec['post_orbit']
    if not op['success']:return dict(status='BLOCKED')
    x=np.array(op['state']);model=Augmented(dict(s,soc=float(x[12])),mode)
    model.base.load_profile=lambda t:3000 if stage=='pre' else s['load_post_W']
    idx=np.r_[0:12,13,15] if mode=='pi' else np.r_[0:12,13]
    scale=np.r_[340.,np.repeat(20.,3),np.repeat(250.,3),np.repeat(20.,3),377.,1.,5.]
    if mode=='pi':scale=np.r_[scale,5.]
    def field(q):
        y=x.copy();y[idx]+=q*scale
        return model.rotating(0.,y,x[10],True)[idx]/scale
    n=len(idx);zero=np.zeros(n);a=period_map_jacobian(field,zero,np.ones(n),5e-6)
    direction=np.cos(np.arange(n)+.5);direction/=np.linalg.norm(direction)
    reference=expm(op['period_s']*a)@direction
    errors=[]
    for steps,eps in ((12,2e-5),(24,1e-5),(48,1e-5)):
        phi=nonlinear_period_map(field,a,op['period_s'],steps)
        actual=(phi(eps*direction)-phi(-eps*direction))/(2*eps)
        errors.append(dict(steps=steps,epsilon=eps,max_error=float(max(abs(actual-reference)))))
    return dict(status='PASS' if max(e['max_error'] for e in errors)<5e-4 else 'REVIEW',errors=errors,dimension=n)

if __name__=='__main__':
    output={}
    for case in ('H3','H4','J2','J3','J4'):
        s=next(s for s in SCENARIOS if s['id']==case)
        for mode in ('feedforward','pi'):
            p=OUT/f'{case}_{mode}.json'
            if not p.exists():continue
            rec=json.loads(p.read_text())
            if 'post_orbit' not in rec:continue
            output[f'{case}_{mode}']={stage:check(s,mode,stage,rec) for stage in ('pre','post')}
    write_json(OUT/'directional_checks.json',output)
    print(json.dumps(output,indent=2))
