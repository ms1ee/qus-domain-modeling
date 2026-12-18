"""Susceptible-Infectious (SI) model.

Equations (contact rate r, transmission probability beta):
    dS/dt = -beta * r * S * I / N
    dI/dt = +beta * r * S * I / N
"""

import numpy as np

from models.numerics import rk4_integrate
from validation import (
    MAX_RATE,
    check_initial_conditions,
    check_non_negative,
    check_population,
    check_time_parameters,
    merge_config,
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


def si_derivatives(y, k, N):
    """Right-hand side of the SI model; ``k`` is the effective rate beta*r."""
    S, I = y[0], y[1]
    new_infections = k * S * I / N
    return np.array([-new_infections, new_infections])


class SIModel:
    """SI model simulation with validated parameters."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_population(cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"], upper=MAX_RATE)
        self.r = check_non_negative("r", cfg["r"], upper=MAX_RATE)
        self.S0 = check_non_negative("S0", cfg["S0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        check_initial_conditions(self.N, {"S0": self.S0, "I0": self.I0})
        self.days, self.dt = check_time_parameters(cfg["days"], cfg["dt"])

    def run_simulation(self):
        """Run the simulation and return daily values from day 0 to ``days``."""
        k = self.beta * self.r
        traj = rk4_integrate(
            lambda y: si_derivatives(y, k, self.N),
            [self.S0, self.I0],
            self.days,
            self.dt,
        )
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
        }
