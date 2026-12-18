"""Susceptible-Infectious (SI) model.

    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

import numpy as np

from models._common import (ConfigErrors, check_days, check_number,
                            check_population, integrate_daily, steps_per_day)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


class SIModel:
    """SI epidemic model with daily output."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        errors = ConfigErrors()
        self.N = errors.run(lambda: check_number("N", cfg["N"], minimum=0, strict_min=True))
        self.beta = errors.run(lambda: check_number("beta", cfg["beta"], minimum=0))
        self.r = errors.run(lambda: check_number("r", cfg["r"], minimum=0))
        self.S0 = errors.run(lambda: check_number("S0", cfg["S0"], minimum=0))
        self.I0 = errors.run(lambda: check_number("I0", cfg["I0"], minimum=0))
        self.days = errors.run(lambda: check_days(cfg["days"]))
        self.dt = cfg["dt"]
        self.steps_per_day = errors.run(lambda: steps_per_day(cfg["dt"]))
        if None not in (self.N, self.S0, self.I0):
            errors.run(lambda: check_population(self.N, {"S0": self.S0, "I0": self.I0}))
        errors.raise_if_any("Invalid SI model configuration")
        self.S = None
        self.I = None

    def _derivative(self, y):
        """Right-hand side of the SI equations."""
        S, I = y
        new = self.beta * self.r * S * I / self.N
        return np.array([-new, new])

    def run_simulation(self):
        """Integrate from day 0 to ``days``; return daily arrays under keys 'S' and 'I'."""
        traj = integrate_daily(self._derivative, [self.S0, self.I0], self.days,
                               self.steps_per_day)
        self.S = traj[:, 0].copy()
        self.I = traj[:, 1].copy()
        return {"S": self.S.copy(), "I": self.I.copy()}
