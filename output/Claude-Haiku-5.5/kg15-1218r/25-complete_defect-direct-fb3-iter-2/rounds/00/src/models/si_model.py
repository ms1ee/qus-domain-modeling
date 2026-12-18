"""Susceptible-Infectious (SI) model.

Equations:
    dS/dt = -beta * r * S * I / N
    dI/dt = +beta * r * S * I / N
"""

import numpy as np

from models.common import (check_population, check_rates, check_time, get_float,
                           merge_config, rk4_integrate)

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
    """SI model simulated with a fourth-order Runge-Kutta integrator."""

    def __init__(self, config=None):
        self.config = merge_config(DEFAULT_CONFIG, config)
        cfg = self.config
        self.N = get_float(cfg, "N")
        self.beta = get_float(cfg, "beta")
        self.r = get_float(cfg, "r")
        self.S0 = get_float(cfg, "S0")
        self.I0 = get_float(cfg, "I0")
        self.dt = get_float(cfg, "dt")
        self.days = check_time(get_float(cfg, "days"), self.dt)
        self._validate()

    def _validate(self):
        """Check populations and rates; raises ValueError on invalid input."""
        check_population(self.N, {"S0": self.S0, "I0": self.I0})
        check_rates({"beta": self.beta, "r": self.r})

    def _derivative(self, y):
        """Right-hand side of the SI equations for state y = [S, I]."""
        s, i = y
        new_infections = self.beta * self.r * s * i / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with numpy arrays "S", "I" (one value per day from day 0 to
            ``days``) and "time" (day index).
        """
        states = rk4_integrate(self._derivative, [self.S0, self.I0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": states[:, 0].copy(),
            "I": states[:, 1].copy(),
        }
