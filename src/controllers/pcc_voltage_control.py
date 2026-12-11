"""Optional causal PCC-amplitude regulation for the existing GFM controller."""
from __future__ import annotations
import numpy as np
from controllers.gfm_controller import GFMController


class PCCVoltageGFM(GFMController):
    """Measured-current feedforward, optionally with PI amplitude feedback.

    The integrator state is supplied by the enclosing plant at every RHS call.
    Neither controller stores or advances its own dynamic state.
    """
    def __init__(self, *, mode, feedforward_ohm, kp, ki, kaw, **kwargs):
        super().__init__(**kwargs)
        if mode not in ('feedforward', 'pi'):
            raise ValueError('mode must be feedforward or pi')
        self.mode = mode
        self.feedforward_ohm = float(feedforward_ohm)
        self.kp, self.ki, self.kaw = float(kp), float(ki), float(kaw)
        self.integrator = 0.0
        self.integrator_derivative = 0.0
        self.last_raw = self.last_applied = 110.0

    def compute_control(self, t, theta, xi_vdc, vdc_eff, v_pcc, i1, i2, plant, ipv, **kwargs):
        error = 110.0 - np.linalg.norm(v_pcc)/np.sqrt(3.0)
        feedforward = self.feedforward_ohm*np.linalg.norm(i2)/np.sqrt(3.0)
        raw = 110.0 + feedforward
        if self.mode == 'pi':
            raw += self.kp*error + self.integrator
        maximum = self.m_base*max(vdc_eff,0.0)/(2*np.sqrt(2.0))
        applied = float(np.clip(raw,0.0,maximum)) if vdc_eff >= plant.v_uvlo else 0.0
        self.last_raw, self.last_applied = float(raw), applied
        self.integrator_derivative = (self.ki*error + self.kaw*(applied-raw)) if self.mode == 'pi' else 0.0
        # Delegate power, frequency and bridge calculations to the historical controller.
        # Its modulator validates a positive reference, including during UVLO.
        old = self.modulator.v_ln_rms
        self.modulator.v_ln_rms = max(applied,1e-12)
        try:
            return super().compute_control(t,theta,xi_vdc,vdc_eff,v_pcc,i1,i2,plant,ipv,**kwargs)
        finally:
            self.modulator.v_ln_rms = old
