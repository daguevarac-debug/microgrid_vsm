"""Independent directional derivative of the original inertial-frame period map."""
from concurrent.futures import ProcessPoolExecutor
import json
import argparse

import numpy as np
from scipy.integrate import solve_ivp
from validation.bat26_vsg_verification import FAST, OUT, PROTOCOL, SCALE, frozen_rhs, jobs, model_for, write_json


def check(job):
    k,s = job
    directory = OUT/s['id']/k
    model = model_for(s,*PROTOCOL['strategies'][k])
    verification = json.loads((directory/'verification.json').read_text())
    results = {}
    # Includes all coordinates, zero sequence, omega, theta and RC.
    direction = np.cos(np.arange(13)+0.5)
    direction /= np.linalg.norm(direction)
    eps = 1e-4
    for stage in ('pre','post'):
        op = verification.get(stage,{})
        if op.get('verdict')!='PASS':
            continue
        model.load_profile = lambda t: op['load_W']
        x,T = np.array(op['state']),op['period_s']
        ends = []
        for sign in (1.,-1.):
            y = x.copy()
            y[FAST] += sign*eps*SCALE*direction
            sol = solve_ivp(frozen_rhs(model),(0,T),y,method='DOP853',rtol=2e-11,
                            atol=2e-13,max_step=T/256)
            if not sol.success or sol.t[-1]!=T:
                raise RuntimeError(sol.message)
            ends.append(sol.y[FAST,-1])
        action=(ends[0]-ends[1])/(2*eps*SCALE)
        with np.load(directory/(stage+'_monodromy.npz')) as mat:
            prediction=mat['reference']@direction
        results[stage]=dict(perturbation=eps,direction=direction.tolist(),action=action.tolist(),
                            prediction=prediction.tolist(),max_error=max(abs(action-prediction)))
    write_json(directory/'abc_map_check.json',results)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--available',action='store_true')
    args = parser.parse_args()
    work = jobs()
    if args.available:
        work = [(k,s) for k,s in work if (OUT/s['id']/k/'floquet.json').exists()
                and not (OUT/s['id']/k/'abc_map_check.json').exists()]
    with ProcessPoolExecutor(2) as pool:
        list(pool.map(check,work))
