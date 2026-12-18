"""Susceptible-Infectious-Recovered (SIR) epidemic model.

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
"""

import numpy as np

from ._ode_utils import integrate_ode, validate_time_settings

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,        # None -> N - I0 - R0
    "I0": 1,
    "R0": 0,           # initial number of recovered individuals
    "days": 100,
    "dt": 1.0,
}


class SIRModel:
    """SIR model with daily output and basic reproduction number beta/gamma."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.name = "SIR"
        self.N = int(cfg["N"])
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.I0 = float(cfg["I0"])
        self.R0 = float(cfg["R0"])
        self.S0 = (self.N - self.I0 - self.R0) if cfg["S0"] is None else float(cfg["S0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.time_step = self.dt
        self.basic_reproduction_number = None
        self._validate()
        self.basic_reproduction_number = self.beta / self.gamma

    def _validate(self):
        """Raise ValueError for unusable parameters instead of failing later."""
        if self.N <= 0:
            raise ValueError("total population N must be positive")
        if self.beta < 0:
            raise ValueError("transmission rate beta must be non-negative")
        if self.gamma <= 0:
            raise ValueError("recovery rate gamma must be positive "
                             "(R0 = beta/gamma is undefined for gamma = 0)")
        if self.S0 < 0 or self.I0 < 0 or self.R0 < 0:
            raise ValueError("initial states S0, I0 and R0 must be non-negative")
        if abs(self.S0 + self.I0 + self.R0 - self.N) > 1e-6 * self.N:
            raise ValueError("S0 + I0 + R0 must equal N")
        validate_time_settings(self.days, self.dt)

    def run_simulation(self):
        """Integrate the SIR system and return {"S", "I", "R"} arrays (days + 1 values)."""
        n, beta, gamma = self.N, self.beta, self.gamma

        def rhs(_t, y):
            s, i, _r = y
            new_infections = beta * s * i / n
            return [-new_infections, new_infections - gamma * i, gamma * i]

        y = integrate_ode(rhs, [self.S0, self.I0, self.R0], self.days, self.time_step)
        return {"S": np.clip(y[0], 0.0, None),
                "I": np.clip(y[1], 0.0, None),
                "R": np.clip(y[2], 0.0, None)}
