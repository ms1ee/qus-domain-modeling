"""Susceptible-Infectious (SI) model.

Equations (rates per day):
    dS/dt = -r * beta * S * I / N
    dI/dt = +r * beta * S * I / N
"""

import numpy as np

from models.numerics import (
    integrate_rk4_daily,
    merge_config,
    require_days,
    require_initial_within_population,
    require_non_negative,
    require_positive,
    require_time_step,
)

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
    """Deterministic SI model integrated with a fixed-step RK4 scheme."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.r = require_non_negative("r", cfg["r"])
        self.S0 = require_non_negative("S0", cfg["S0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        require_initial_within_population(self.N, {"S0": self.S0, "I0": self.I0})
        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])

    def run_simulation(self):
        """Integrate the model and return daily S and I values.

        Returns a dict with numpy arrays "S", "I" (one value per day from day 0
        to ``days``) and "time" (the day indices).
        """
        factor = self.r * self.beta / self.N

        def rhs(y):
            s, i = y
            infection = factor * s * i
            return np.array([-infection, infection])

        traj = integrate_rk4_daily(rhs, [self.S0, self.I0], self.days, self.dt)
        return {
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
            "time": np.arange(self.days + 1),
        }
