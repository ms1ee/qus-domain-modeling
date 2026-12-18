"""Susceptible-Infectious (SI) model."""

import numpy as np

from models.numerics import (check_nonnegative, check_population_total,
                             check_positive, integrate_rk4, merge_config,
                             validate_days)
from config import MODEL_PARAMETERS  # noqa: F401  (documents the PRD parameter source)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": None,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.r = check_nonnegative("r", cfg["r"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        s0 = cfg["S0"] if cfg["S0"] is not None else self.N - self.I0
        self.S0 = check_nonnegative("S0", s0)
        check_population_total(self.S0 + self.I0, self.N, "SI initial state")
        self.days = validate_days(cfg["days"])
        self.dt = check_positive("dt", cfg["dt"])

    def run_simulation(self):
        """Integrate the SI equations; returns time, S and I arrays (one value per day)."""
        def deriv(y):
            s, i = y
            new_infections = self.beta * self.r * s * i / self.N
            return np.array([-new_infections, new_infections])

        traj = integrate_rk4(deriv, [self.S0, self.I0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
        }
