"""Susceptible-Infectious (SI) model.

dS/dt = -beta * r * S * I / N
dI/dt =  beta * r * S * I / N
"""

import numpy as np

from .common import check_days, check_number, check_population, rk4_integrate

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
    """Deterministic SI model integrated with fixed-step RK4."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        self.N = check_number("N", cfg["N"], allow_zero=False)
        self.beta = check_number("beta", cfg["beta"])
        self.r = check_number("r", cfg["r"])
        self.S0 = check_number("S0", cfg["S0"])
        self.I0 = check_number("I0", cfg["I0"])
        self.days = check_days(cfg["days"])
        self.dt = check_number("dt", cfg["dt"], allow_zero=False)
        check_population(self.N, {"S0": self.S0, "I0": self.I0})

    def _derivatives(self, y):
        """Right-hand side of the SI system for state y = [S, I]."""
        susceptible, infected = y
        new_infections = self.beta * self.r * susceptible * infected / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Return a dict with 'time', 'S' and 'I' arrays (one value per day)."""
        trajectory = rk4_integrate(
            self._derivatives, [self.S0, self.I0], self.days, self.dt
        )
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": trajectory[:, 0].copy(),
            "I": trajectory[:, 1].copy(),
        }
