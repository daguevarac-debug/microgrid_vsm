"""Cross-check first-cycle extrema using the inertial abc model and adaptive DOP853."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import numpy as np
from scipy.integrate import solve_ivp
from validation.bat26_vsg_verification import (
    OUT, PROTOCOL, dense_ac, initial, jobs, model_for, write_json,
)


def check(job):
    strategy,s = job
    model = model_for(s,*PROTOCOL['strategies'][strategy])
    x,fit,residual = initial(model,s)
    directory = OUT/s['id']/strategy
    verification = json.loads((directory/'verification.json').read_text())
    if verification['pre']['verdict'] != 'PASS':
        return
    if not fit.success or residual > 1e-7:
        raise RuntimeError('Previously accepted orbit could not be reproduced')
    model.load_profile = lambda t: s['load_post_W']
    period = verification['pre']['period_s']
    results = {}
    for label,tol,step in [('coarse',1e-7,80e-6),('fine',1e-10,25e-6)]:
        sol = solve_ivp(model.system_dynamics,(0,period),x,method='DOP853',
                        rtol=tol,atol=tol/100,max_step=step,dense_output=True)
        if not sol.success or sol.t[-1]!=period:
            raise RuntimeError(sol.message)
        results[label]=dict(ac=dense_ac(sol,model,step/2,period),nfev=sol.nfev)
    results['horizon_s']=period
    write_json(directory/'abc_check.json',results)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--available',action='store_true')
    args = parser.parse_args()
    tasks = jobs()
    if args.available:
        tasks = [(k,s) for k,s in tasks if (OUT/s['id']/k/'verification.json').exists()
                 and not (OUT/s['id']/k/'abc_check.json').exists()]
    with ProcessPoolExecutor(2) as pool:
        list(pool.map(check,tasks))
