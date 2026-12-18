"""SI (Susceptible-Infectious) epidemic model."""

import numpy as np

from models.base import (check_days, check_dt, check_number,
                         check_population, integrate_daily, merge_config)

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
    """Deterministic SI model.

    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        self.N = check_number("N", cfg["N"], minimum=0, strict=True)
        self.beta = check_number("beta", cfg["beta"], minimum=0)
        self.r = check_number("r", cfg["r"], minimum=0)
        self.S0 = check_number("S0", cfg["S0"], minimum=0)
        self.I0 = check_number("I0", cfg["I0"], minimum=0)
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        check_population(self.N, {"S0": self.S0, "I0": self.I0}, exact=False)
        self.S = None
        self.I = None

    def _rhs(self, y):
        """Right-hand side of the SI equations."""
        s, i = y
        infection = self.beta * self.r * s * i / self.N
        return np.array([-infection, infection])

    def run_simulation(self):
        """Run the simulation and return arrays for each day from 0 to ``days``."""
        traj = integrate_daily(self._rhs, [self.S0, self.I0], self.days, self.dt)
        self.S = traj[:, 0].copy()
        self.I = traj[:, 1].copy()
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": self.S,
            "I": self.I,
        }
