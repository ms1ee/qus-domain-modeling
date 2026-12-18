"""SI (Susceptible-Infectious) epidemic model.

Equations (N total population, r contact rate, beta transmission probability):
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

import numpy as np

from models.integrator import integrate_rk4
from validators import (
    check_time_step,
    require_non_negative,
    require_positive,
    require_positive_int,
)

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
    """Deterministic SI model with a configurable contact rate."""

    def __init__(self, config=None):
        self.config = dict(DEFAULT_CONFIG)
        if config:
            self.config.update(config)
        cfg = self.config
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.r = require_non_negative("r", cfg["r"])
        self.S0 = require_non_negative("S0", cfg["S0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.days = require_positive_int("days", cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        if self.S0 + self.I0 > self.N * (1 + 1e-9):
            raise ValueError("S0 + I0 must not exceed the total population N")

    @property
    def transmission_rate(self):
        """Effective per-day transmission rate beta * r."""
        return self.beta * self.r

    def run_simulation(self):
        """Integrate the model and return daily S and I trajectories."""
        rate = self.transmission_rate
        population = self.N

        def rhs(y):
            new_infections = rate * y[0] * y[1] / population
            return np.array([-new_infections, new_infections])

        traj = integrate_rk4(rhs, [self.S0, self.I0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
        }
