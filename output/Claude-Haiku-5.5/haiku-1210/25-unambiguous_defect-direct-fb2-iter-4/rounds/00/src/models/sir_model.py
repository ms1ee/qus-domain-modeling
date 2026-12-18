"""Susceptible-Infectious-Recovered (SIR) model."""

import logging
import math

import numpy as np

from models.base import (
    integrate_ode,
    require_non_negative,
    require_positive,
    validate_time_settings,
)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


class SIRModel:
    """SIR model.

    dS/dt = -beta * S * I / N
    dI/dt = beta * S * I / N - gamma * I
    dR/dt = gamma * I

    Config key ``R0`` is the initial number of recovered individuals.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R_init = require_non_negative("R0", cfg["R0"])
        if self.I0 + self.R_init > self.N:
            raise ValueError("I0 + R0 exceeds the total population N")
        if cfg["S0"] is None:
            self.S0 = self.N - self.I0 - self.R_init
        else:
            self.S0 = require_non_negative("S0", cfg["S0"])
        if self.S0 + self.I0 + self.R_init > self.N * (1.0 + 1e-12):
            raise ValueError("S0 + I0 + R0 exceeds the total population N")
        self.days, self.dt = validate_time_settings(cfg["days"], cfg["dt"])
        if self.gamma == 0:
            logger.warning("gamma is zero: no recovery; basic reproduction number is infinite")

    def basic_reproduction_number(self):
        """Return R0 = beta / gamma (infinite when gamma is zero)."""
        if self.gamma == 0:
            return math.inf if self.beta > 0 else 0.0
        return self.beta / self.gamma

    def _rhs(self, y):
        """Right-hand side of the SIR equations."""
        susceptible, infected, _recovered = y
        infection = self.beta * susceptible * infected / self.N
        recovery = self.gamma * infected
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self):
        """Run the simulation.

        Returns
        -------
        dict
            ``"S"``, ``"I"``, ``"R"``: arrays with one value per day (day 0..days).
        """
        trajectory = integrate_ode(
            self._rhs, [self.S0, self.I0, self.R_init], self.days, self.dt
        )
        return {
            "S": trajectory[:, 0].copy(),
            "I": trajectory[:, 1].copy(),
            "R": trajectory[:, 2].copy(),
        }
