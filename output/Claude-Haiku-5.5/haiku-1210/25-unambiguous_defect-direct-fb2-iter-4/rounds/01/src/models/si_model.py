"""Susceptible-Infectious (SI) model with contact-based transmission."""

import numpy as np

from models.base import (
    integrate_ode,
    require_non_negative,
    require_positive,
    validate_time_settings,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999.0,
    "I0": 1.0,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """SI model.

    dS/dt = -beta * r * S * I / N
    dI/dt = +beta * r * S * I / N
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.r = require_non_negative("r", cfg["r"])
        self.S0 = require_non_negative("S0", cfg["S0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        if self.S0 + self.I0 > self.N * (1.0 + 1e-12):
            raise ValueError(f"S0 + I0 ({self.S0 + self.I0}) exceeds N ({self.N})")
        self.days, self.dt = validate_time_settings(cfg["days"], cfg["dt"])

    def _rhs(self, y):
        """Right-hand side of the SI equations."""
        susceptible, infected = y
        new_infections = self.beta * self.r * susceptible * infected / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Run the simulation.

        Returns
        -------
        dict
            ``"S"`` and ``"I"``: arrays with one value per day (day 0..days).
        """
        trajectory = integrate_ode(self._rhs, [self.S0, self.I0], self.days, self.dt)
        return {"S": trajectory[:, 0].copy(), "I": trajectory[:, 1].copy()}
