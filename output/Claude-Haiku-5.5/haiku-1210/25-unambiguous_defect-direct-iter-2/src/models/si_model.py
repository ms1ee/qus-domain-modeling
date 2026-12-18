"""Deterministic SI (Susceptible-Infectious) model."""

import numpy as np

from config import SI_DEFAULTS
from models.common import integrate_daily
from validation import (merge_config, require_days, require_dt,
                        require_nonnegative, require_population_balance,
                        require_positive)


class SIModel:
    """SI model with force of infection ``beta * r * S * I / N``.

    Configuration keys are listed in ``config.SI_DEFAULTS``.  Invalid values
    raise ``ValueError``.
    """

    def __init__(self, config=None):
        cfg = merge_config(SI_DEFAULTS, config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.r = require_nonnegative("r", cfg["r"])
        self.S0 = require_nonnegative("S0", cfg["S0"])
        self.I0 = require_nonnegative("I0", cfg["I0"])
        self.days = require_days(cfg["days"])
        self.dt = require_dt(cfg["dt"])
        require_population_balance(self.N, {"S0": self.S0, "I0": self.I0})

    def _deriv(self, y):
        """Right-hand side of the SI equations."""
        susceptible, infected = y
        new_infections = self.beta * self.r * susceptible * infected / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Simulate ``days`` days.

        Returns a dict with numpy arrays ``"S"`` and ``"I"`` (one value per
        day, day 0 to day ``days`` inclusive).
        """
        traj = integrate_daily(self._deriv, [self.S0, self.I0], self.dt,
                               self.days)
        return {"S": traj[:, 0], "I": traj[:, 1]}
