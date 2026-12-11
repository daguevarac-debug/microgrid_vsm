"""Full-horizon inertial-frame check of the selected pair for both load-step sizes."""
import argparse
import json
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from scipy.integrate import solve_ivp
from validation.bat26_vsg_verification import (
    OUT, PROTOCOL, dense_ac, measured_rows, model_for, write_json,
)


def check(s):
    model = model_for(s,*PROTOCOL['strategies']['sobol'])
    # Read the independently verified pre-event admission before perturbing.
    directory = OUT/s['id']/'sobol'
    case = json.loads((directory/'verification.json').read_text())
    if case['pre']['verdict'] != 'PASS':
        return
    x = np.array(case['pre']['state'])
    model.load_profile=lambda t:s['load_post_W']
    horizon=PROTOCOL['horizon_s']
    def event(t,y):
        return y[0]-201.
    event.terminal,event.direction=True,-1
    sol=solve_ivp(model.system_dynamics,(0.,horizon),x,method='LSODA',rtol=1e-7,
                  atol=1e-9,max_step=1e-4,dense_output=True,events=event)
    if not sol.success or sol.t[-1]!=horizon:
        raise RuntimeError(sol.message)
    with np.load(directory/'trajectory.npz') as dat:
        t=dat['time_s']
        sel=np.unique(np.r_[np.arange(0,len(t),10),len(t)-1])
        a=measured_rows(model,t[sel],sol.sol(t[sel]))
        differences=abs(a-dat['signals'][sel]).max(axis=0)
        ac=dense_ac(sol,model,50e-6,horizon)
        write_json(directory/'full_abc_check.json',dict(horizon_s=sol.t[-1],nfev=sol.nfev,
                   ac_dense=ac,points_compared=len(sel),
                   abs_max_signal_delta=dict(zip(dat['columns'],differences))))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case',choices=('H1','H4'),action='append')
    args = parser.parse_args()
    cases = args.case or ('H1','H4')
    with ProcessPoolExecutor(2) as pool:
        list(pool.map(check,[s for s in PROTOCOL['scenarios'] if s['id'] in cases]))
