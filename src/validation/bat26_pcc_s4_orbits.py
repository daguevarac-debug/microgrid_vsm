"""Explicit physical checks of S4 pilot orbits at both loads."""
import json
import numpy as np
from validation.bat26_pcc_pilot import OUT as PILOT, PROTOCOL, Augmented
from validation.bat26_pcc_final import OUT, check_orbit
from validation.bat26_pcc_design import analyze
from validation.bat26_vsg_verification import write_json

if __name__=='__main__':
    s=PROTOCOL['scenarios'][3];results={}
    for mode in ('feedforward','pi'):
        results[mode]={}
        initial=json.loads((PILOT/f'S4_{mode}_initial.json').read_text())
        post=json.loads((PILOT/f'S4_{mode}_post_floquet.json').read_text())['orbit']
        for stage,orbit,load in [('pre',initial,3000),('post',post,3600)]:
            x=np.array(orbit['state']);m=Augmented(dict(s,soc=x[12]),mode);m.base.load_profile=lambda t:load
            results[mode][stage]=dict(admissibility=check_orbit(m,x,orbit),modal=analyze(dict(s,soc=x[12]),mode,orbit,load_W=load))
    write_json(OUT/'S4_orbit_checks.json',results)
    print(json.dumps(results,indent=2))
