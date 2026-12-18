"""Susceptible-Infectious (SI) model.

Contact-based dynamics:
    dS/dt = -beta * r * S * I / N
    dI/dt = +beta * r * S * I / N
"""

import numpy as np

from .integrator import rk4_daily
from .param_checks import (check_population, check_time_parameters,
                           require_non_negative, require_positive, to_float)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": None,      # defaults to N - I0
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """SI model integrated with a fixed-step RK4 scheme."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = require_positive("population N", cfg["N"])
        self.beta = require_non_negative("transmission rate beta", cfg["beta"])
        self.r = require_non_negative("contact rate r", cfg["r"])
        self.I0 = require_non_negative("initial infected I0", cfg["I0"])
        s0 = cfg["S0"] if cfg["S0"] is not None else self.N - self.I0
        self.S0 = to_float("initial susceptible S0", s0)
        check_population(self.N, {"S0": self.S0, "I0": self.I0})
        self.days, self.dt = check_time_parameters(cfg["days"], cfg["dt"])

    def _rhs(self, _time, state):
        S, I = state
        new_infections = self.beta * self.r * S * I / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Return {"time", "S", "I"}; arrays hold one value per day (day 0 .. days)."""
        traj = rk4_daily(self._rhs, [self.S0, self.I0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
        }
