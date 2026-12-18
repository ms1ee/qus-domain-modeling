"""Susceptible-Infectious (SI) model.

Dynamics (N = total population, r = contact rate, beta = transmission rate):
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

import numpy as np

from models.integrator import rk4_integrate
from utils import (
    check_conservation,
    check_days,
    check_dt,
    check_non_negative,
    check_population_split,
    check_positive,
    check_range,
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
MAX_RATE = 100.0


class SIModel:
    """SI epidemic model with RK4 integration sampled daily."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_range("beta", cfg["beta"], 0.0, MAX_RATE)
        self.r = check_range("r", cfg["r"], 0.0, 1e4)
        self.S0 = check_non_negative("S0", cfg["S0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        check_population_split(self.N, {"S0": self.S0, "I0": self.I0})
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        self.effective_rate = self.beta * self.r

    def _derivative(self, y):
        """Right-hand side of the SI equations."""
        s, i = y
        new_infections = self.effective_rate * s * i / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Run the simulation; returns arrays 'S', 'I' and 'time' (days 0..days)."""
        traj = rk4_integrate(self._derivative, [self.S0, self.I0], self.days, self.dt)
        s_values = traj[:, 0].copy()
        i_values = traj[:, 1].copy()
        check_conservation([s_values, i_values], self.N, "SI")
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": s_values,
            "I": i_values,
        }
