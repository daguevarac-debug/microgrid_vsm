"""Periodic initialization and pilot evaluation of optional PCC voltage control."""
from __future__ import annotations
import argparse, csv, json
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares, minimize_scalar
from scipy.linalg import expm, null_space
from validation.bat26_vsg_verification import PROTOCOL, OUT as OLD, model_for, J, write_json
from validation.run_bat26_vsg_periodic import IDX, S, DERS
from validation.validate_objective2_small_signal_stability import period_map_jacobian
from controllers.pcc_voltage_control import PCCVoltageGFM

OUT=OLD.parent/'bat26_vsg_pcc_control'
# Pre-registered design, feedforward is average measured-current slope 3.194/9.57.
# PI crossover targeted near 1 rad/s, far below 10 krad/s LCL modes; low-frequency PCC/bridge gain ~0.97.
GAINS=dict(feedforward_ohm=.334,kp=.1,ki=1.0,kaw=20.0)

class Augmented:
    def __init__(self,s,mode):
        self.base=model_for(s,126.400642,629.032697)
        self.mode=mode
        self.controller=PCCVoltageGFM(mode=mode,p_ref=4000,inertia_m=126.400642,damping_d=629.032697,**GAINS)
        self.base.controller=self.controller
    def rhs(self,t,x,freeze=False):
        self.controller.integrator=float(x[15])
        d=np.asarray(self.base.system_dynamics(t,x[:15]))
        if freeze:d[12]=d[14]=0.
        return np.r_[d,self.controller.integrator_derivative]
    def rotating(self,t,x,speed,freeze=False):
        d=self.rhs(t,x,freeze)
        for k in (1,4,7):d[k:k+3]-=speed*(J@x[k:k+3])
        d[11]-=speed
        return d


def initialize(s,mode, load_W=3000., throughput=0., seed_state=None):
    m=Augmented(s,mode)
    m.base.load_profile=lambda t:load_W
    seed=json.loads((OLD/s['id']/'sobol'/'verification.json').read_text())['pre']['state'] if seed_state is None else seed_state
    inds=np.r_[IDX,15] if mode=='pi' else IDX
    scales=np.r_[S,5.] if mode=='pi' else S
    ders=np.r_[DERS,10.] if mode=='pi' else DERS
    def unpack(z):
        x=np.zeros(16);x[inds]=z*scales;x[12]=s['soc'];x[14]=throughput;return x
    def fun(z):
        x=unpack(z);d=m.rotating(0,x,x[10],True);return d[inds]/ders
    z=np.r_[np.asarray(seed)[IDX]/S,float(seed[15]) if len(seed)>15 else 0.] if mode=='pi' else np.asarray(seed)[IDX]/S
    low=np.r_[205/340,np.repeat(-5.,3),np.repeat(-3.,3),np.repeat(-5.,3),350/377,-3.]
    high=np.r_[450/340,np.repeat(5.,3),np.repeat(3.,3),np.repeat(5.,3),410/377,3.]
    if mode=='pi':low=np.r_[low,-30.];high=np.r_[high,30.]
    fit=least_squares(fun,z,bounds=(low,high),xtol=1e-12,ftol=1e-12,gtol=1e-12,max_nfev=1200)
    x=unpack(fit.x);res=float(max(abs(fun(fit.x))));period=2*np.pi/x[10]
    sol=solve_ivp(lambda t,y:m.rhs(t,y,True),(0,period),x,method='DOP853',rtol=1e-9,atol=1e-11,max_step=period/128)
    diff=sol.y[:,-1]-x;diff[11]-=2*np.pi
    closure=float(np.linalg.norm(diff[np.r_[0:12,13,15]]/np.r_[340,np.repeat(20.,3),np.repeat(250.,3),np.repeat(20.,3),377.,1.,5.,5.],np.inf))
    ok=bool(fit.success and res<1e-7 and sol.success and abs(sol.t[-1]-period)<1e-12 and closure<1e-6)
    return m,x,dict(success=ok,root_success=bool(fit.success),root_residual=res,period_s=period,closure=closure,state=x.tolist(),message=fit.message)


def main():
    for mode in ('feedforward','pi'):
        for s in PROTOCOL['scenarios'][:4]:
            model,x,result=initialize(s,mode)
            write_json(OUT/f"{s['id']}_{mode}_initial.json",result)
            print(mode,s['id'],result['success'],result['root_residual'],result['closure'],flush=True)

if __name__=='__main__':main()
