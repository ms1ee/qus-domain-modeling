"""Susceptible-Exposed-Infectious-Recovered (SEIR) model with contact rate.

    force   = beta * r * (I + latent_infectiousness * E) / N
    dS/dt   = -force * S
    dE/dt   =  force * S - sigma * E
    dI/dt   =  sigma * E - gamma * I
    dR/dt   =  gamma * I

``latent_infectiousness`` is 0 by default (exposed individuals are not
infectious).  Setting it to a positive value (typically 1) models infectiousness
during the incubation period and is used by the latent-period comparison.
"""

from __future__ import annotations

import logging

import numpy as np

from config import SEIR_DEFAULTS
from models.base import (
    check_population_sum,
    merge_config,
    require_non_negative,
    require_positive,
    rk4_integrate,
    validate_time_settings,
)

logger = logging.getLogger(__name__)


class SEIRModel:
    """Deterministic SEIR model with contact rate r.

    With ``config=None`` the PRD parameters are used: N=10000, S0=N-1, E0=0,
    I0=1, R0=0, beta=0.03, sigma=0.1, gamma=0.1, r=20.
    """

    def __init__(self, config=None):
        cfg = merge_config(SEIR_DEFAULTS, config)
        self.model_name = "SEIR"
        self.model_type = "deterministic compartmental"
        self.N = require_positive("population N", cfg["N"])
        self.beta = require_non_negative("transmission rate beta", cfg["beta"])
        self.sigma = require_positive("incubation-to-infection rate sigma", cfg["sigma"])
        self.gamma = require_positive("recovery rate gamma", cfg["gamma"])
        self.r = require_non_negative("contact rate r", cfg["r"])
        self.latent_infectiousness = require_non_negative(
            "latent_infectiousness", cfg["latent_infectiousness"]
        )
        self.E0 = require_non_negative("E0", cfg["E0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R0 = require_non_negative("initial recovered R0", cfg["R0"])
        s0 = cfg["S0"] if cfg["S0"] is not None else self.N - self.E0 - self.I0 - self.R0
        self.S0 = require_non_negative("S0", s0)
        check_population_sum(self.N, {"S": self.S0, "E": self.E0, "I": self.I0, "R": self.R0})
        self.simulation_days, self.dt = validate_time_settings(cfg["days"], cfg["dt"])
        self.days = self.simulation_days
        # Basic reproduction number of the model without latent infectiousness.
        self.basic_reproduction_number = self.beta * self.r / self.gamma

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SEIR system."""
        s, e, i, _ = y
        force = self.beta * self.r * (i + self.latent_infectiousness * e) / self.N
        new_exposures = force * s
        progression = self.sigma * e
        recoveries = self.gamma * i
        return np.array(
            [-new_exposures, new_exposures - progression, progression - recoveries, recoveries]
        )

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns:
            dict with "S", "E", "I", "R", "time" numpy arrays (length days + 1)
            and "R0_basic" (float basic reproduction number).
        """
        logger.info("Running SEIR model for %d days (R0=%.3f)", self.days, self.basic_reproduction_number)
        trajectory = rk4_integrate(
            self._rhs, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt
        )
        return {
            "S": trajectory[:, 0].copy(),
            "E": trajectory[:, 1].copy(),
            "I": trajectory[:, 2].copy(),
            "R": trajectory[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
