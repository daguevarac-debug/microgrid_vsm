"""Audit instantaneous energy discontinuity of the historical R-L step."""
import json
from pathlib import Path
import numpy as np
from validation.bat26_vsg_verification import OUT, PROTOCOL, model_for
from microgrid import BalancedRLLoad

DEST = OUT.parent / 'bat26_vsg_ac_diagnosis'

def audit(case):
    s = next(s for s in PROTOCOL['scenarios'] if s['id'] == case)
    m = model_for(s, *PROTOCOL['strategies']['sobol'])
    record = json.loads((OUT / case / 'sobol' / 'verification.json').read_text())
    x = np.asarray(record['pre']['state'])
    pre = BalancedRLLoad.from_active_power(3000, m.load_power_factor, m.grid_v_ln_rms, m.grid_f_hz)
    post = BalancedRLLoad.from_active_power(s['load_post_W'], m.load_power_factor, m.grid_v_ln_rms, m.grid_f_hz)
    i = x[7:10]
    lcl = m.lcl
    def terms(load):
        di = (x[4:7] - (lcl.R2 + load.r_ohm)*i)/(lcl.L2 + load.l_h)
        vr, vl = load.r_ohm*i, load.l_h*di
        return dict(resistive_V=vr.tolist(), inductive_V=vl.tolist(), pcc_V=(vr+vl).tolist(),
                    pcc_equivalent_V=float(np.linalg.norm(vr+vl)/np.sqrt(3)),
                    magnetic_load_J=float(.5*load.l_h*np.dot(i,i)))
    a,b = terms(pre),terms(post)
    return dict(case=case, pre=a,post=b, magnetic_energy_jump_J=b['magnetic_load_J']-a['magnetic_load_J'],
                filter_magnetic_J=float(.5*lcl.L1*np.dot(x[1:4],x[1:4])+.5*lcl.L2*np.dot(i,i)),
                capacitor_J=float(.5*lcl.Cf*np.dot(x[4:7],x[4:7])),
                initial_vdc_V=float(x[0]), current_i2_A=i.tolist(),
                load_pre=dict(R=pre.r_ohm,L=pre.l_h),load_post=dict(R=post.r_ohm,L=post.l_h))

if __name__ == '__main__':
    DEST.mkdir(exist_ok=True,parents=True)
    result=[audit(s) for s in ('S1','H3','H4')]
    (DEST/'instantaneous_audit.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
