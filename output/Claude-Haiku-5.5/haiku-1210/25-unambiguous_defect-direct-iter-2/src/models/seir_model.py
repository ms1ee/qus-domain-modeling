"""Deterministic SEIR (Susceptible-Exposed-Infectious-Recovered) model."""

import numpy as np

from config import SEIR_DEFAULTS
from models.common import integrate_daily
from validation import (merge_config, require_days, require_dt,
                        require_nonnegative, require_population_balance,
                        require_positive)


class SEIRModel:
    """SEIR model with force of infection ``beta * r * (I + k * E) * S / N``.

    ``k`` is the ``latent_infectiousness`` key: 0 means exposed individuals
    are not infectious (standard SEIR); a positive value makes them
    infectious during the incubation period.
    """

    def __init__(self, config=None):
        cfg = merge_config(SEIR_DEFAULTS, config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.sigma = require_nonnegative("sigma", cfg["sigma"])
        self.gamma = require_nonnegative("gamma", cfg["gamma"])
        self.r = require_nonnegative("r", cfg["r"])
        self.latent_infectiousness = require_nonnegative(
            "latent_infectiousness", cfg["latent_infectiousness"])
        self.S0 = require_nonnegative("S0", cfg["S0"])
        self.E0 = require_nonnegative("E0", cfg["E0"])
        self.I0 = require_nonnegative("I0", cfg["I0"])
        self.R0 = require_nonnegative("R0", cfg["R0"])
        require_population_balance(
            self.N, {"S0": self.S0, "E0": self.E0,
                     "I0": self.I0, "R0": self.R0})
        self.days = require_days(cfg["days"])
        self.dt = require_dt(cfg["dt"])

    def basic_reproduction_number(self):
        """Return R0 = beta * r / gamma (infinity when gamma is zero)."""
        if self.gamma == 0:
            return float("inf")
        return self.beta * self.r / self.gamma

    def _deriv(self, y):
        """Right-hand side of the SEIR equations."""
        susceptible, exposed, infected, _ = y
        force = (self.beta * self.r * susceptible
                 * (infected + self.latent_infectiousness * exposed) / self.N)
        progression = self.sigma * exposed
        recovery = self.gamma * infected
        return np.array([-force,
                         force - progression,
                         progression - recovery,
                         recovery])

    def run_simulation(self):
        """Simulate ``days`` days.

        Returns numpy arrays ``"S"``, ``"E"``, ``"I"``, ``"R"``, ``"time"``
        (day numbers) plus the float ``"R0_basic"``.
        """
        traj = integrate_daily(self._deriv,
                               [self.S0, self.E0, self.I0, self.R0],
                               self.dt, self.days)
        return {
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number()),
        }
