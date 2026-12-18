"""Deterministic SIR (Susceptible-Infectious-Recovered) model."""

import numpy as np

from config import SIR_DEFAULTS
from models.common import integrate_daily
from validation import (merge_config, require_days, require_dt,
                        require_nonnegative, require_population_balance,
                        require_positive)


class SIRModel:
    """SIR compartmental model.

    * ``beta`` (transmission rate) and ``gamma`` (recovery rate) must be
      non-negative.  A zero recovery rate is accepted; the basic reproduction
      number is then reported as infinity instead of failing.
    * Negative rates, non-positive population sizes or inconsistent initial
      counts raise ``ValueError``.
    * ``R0`` in the configuration is the initial number of recovered people.
    """

    def __init__(self, config=None):
        cfg = merge_config(SIR_DEFAULTS, config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.gamma = require_nonnegative("gamma", cfg["gamma"])
        self.I0 = require_nonnegative("I0", cfg["I0"])
        self.R0 = require_nonnegative("R0", cfg["R0"])
        if cfg["S0"] is None:
            self.S0 = self.N - self.I0 - self.R0
            if self.S0 < 0:
                raise ValueError("I0 + R0 exceeds the population N")
        else:
            self.S0 = require_nonnegative("S0", cfg["S0"])
        require_population_balance(
            self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0})
        self.days = require_days(cfg["days"])
        self.dt = require_dt(cfg["dt"])

    def basic_reproduction_number(self):
        """Return R0 = beta / gamma (infinity when gamma is zero)."""
        if self.gamma == 0:
            return float("inf")
        return self.beta / self.gamma

    def _deriv(self, y):
        """Right-hand side of the SIR equations."""
        susceptible, infected, _ = y
        new_infections = self.beta * susceptible * infected / self.N
        recoveries = self.gamma * infected
        return np.array([-new_infections,
                         new_infections - recoveries,
                         recoveries])

    def run_simulation(self):
        """Simulate ``days`` days; returns arrays ``"S"``, ``"I"``, ``"R"``."""
        traj = integrate_daily(self._deriv,
                               [self.S0, self.I0, self.R0],
                               self.dt, self.days)
        return {"S": traj[:, 0], "I": traj[:, 1], "R": traj[:, 2]}
