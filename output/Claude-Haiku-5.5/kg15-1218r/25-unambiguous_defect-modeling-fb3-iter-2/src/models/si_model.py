"""SI (Susceptible-Infectious) epidemic model.

Equations (contact-rate driven transmission):
    dS/dt = -beta * r * S * I / N
    dI/dt = +beta * r * S * I / N
"""

from __future__ import annotations

import numpy as np

from .ode_utils import integrate_rk4
from .validation import (check_dt, check_days, check_nonnegative,
                         check_population, check_positive)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


class SIModel:
    """Susceptible-Infectious model simulated with RK4 integration."""

    def __init__(self, config=None):
        cfg = {**DEFAULT_CONFIG, **(config or {})}
        self.name = "SI"
        self.N = int(check_positive("N", cfg["N"]))
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.r = check_nonnegative("r", cfg["r"])
        self.S0 = check_nonnegative("S0", cfg["S0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        check_population(self.N, {"S0": self.S0, "I0": self.I0})
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])

    def _derivatives(self, _t, y):
        """Right-hand side of the SI equations."""
        susceptible, infectious = y
        new_infections = self.beta * self.r * susceptible * infectious / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> dict:
        """Simulate the model; returns daily arrays under keys "S" and "I"."""
        trajectory = integrate_rk4(self._derivatives,
                                   [self.S0, self.I0], self.days, self.dt)
        return {"S": trajectory[:, 0], "I": trajectory[:, 1]}
