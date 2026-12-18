"""Susceptible-Infectious (SI) epidemic model.

    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

import numpy as np

from ._ode_utils import integrate_ode, validate_time_settings

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """Susceptible-Infectious model producing daily S and I trajectories."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.name = "SI"
        self.N = int(cfg["N"])
        self.beta = float(cfg["beta"])
        self.r = float(cfg["r"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.time_step = self.dt
        self._validate()

    def _validate(self):
        """Reject parameter values that make the model meaningless."""
        if self.N <= 0:
            raise ValueError("total population N must be positive")
        if self.beta < 0:
            raise ValueError("transmission rate beta must be non-negative")
        if self.r < 0:
            raise ValueError("contact rate r must be non-negative")
        if self.S0 < 0 or self.I0 < 0:
            raise ValueError("initial states S0 and I0 must be non-negative")
        if self.S0 + self.I0 > self.N:
            raise ValueError("S0 + I0 must not exceed N")
        validate_time_settings(self.days, self.dt)

    def run_simulation(self):
        """Integrate the SI system and return {"S": array, "I": array} (days + 1 values)."""
        k = self.beta * self.r / self.N

        def rhs(_t, y):
            s, i = y
            new_infections = k * s * i
            return [-new_infections, new_infections]

        y = integrate_ode(rhs, [self.S0, self.I0], self.days, self.time_step)
        return {"S": np.clip(y[0], 0.0, None), "I": np.clip(y[1], 0.0, None)}
