"""Susceptible-Infectious (SI) model with contact-based transmission.

dS/dt = -beta * r * S * I / N
dI/dt =  beta * r * S * I / N

beta is the per-contact transmission probability and r the contact rate.
"""

import numpy as np

from models._checks import (
    check_days,
    check_dt,
    check_nonnegative,
    check_population_split,
    check_positive,
    merge_config,
)
from models.ode_utils import integrate_daily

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
    """Deterministic SI model integrated with a fixed-step RK4 scheme."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.r = check_nonnegative("r", cfg["r"])
        self.S0 = check_nonnegative("S0", cfg["S0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        check_population_split(self.N, {"S0": self.S0, "I0": self.I0})

    def run_simulation(self):
        """Integrate the model and return arrays sampled at days 0..days."""
        rate = self.beta * self.r
        population = self.N

        def rhs(y):
            flow = rate * y[0] * y[1] / population
            return np.array([-flow, flow])

        traj = integrate_daily(rhs, [self.S0, self.I0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
        }
