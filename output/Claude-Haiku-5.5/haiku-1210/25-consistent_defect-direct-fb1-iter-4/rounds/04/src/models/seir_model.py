"""Susceptible-Exposed-Infectious-Recovered (SEIR) epidemic model.

Equations (contact rate r, transmission rate beta)::

    force = r * beta * S * (I + latent_infectivity * E) / N
    dS/dt = -force
    dE/dt =  force - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

``latent_infectivity`` (default 0) controls whether exposed individuals can
transmit during the incubation period. The basic reproduction number is
R0 = r * beta / gamma.
"""

import logging
import math

import numpy as np

from .numerics import rk4_integrate
from .validation import (
    as_config_dict,
    default_susceptible,
    require_in_range,
    require_initial_conditions,
    require_non_negative,
    require_population,
    require_rate,
    require_time,
)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "latent_infectivity": 0.0,
}


class SEIRModel:
    """Deterministic SEIR model. With ``config=None`` the PRD parameters are used
    (N=10000, S0=N-1, E0=0, I0=1, R0=0)."""

    def __init__(self, config=None):
        user_cfg = as_config_dict(config)
        cfg = {**DEFAULT_CONFIG, **user_cfg}
        if "S0" not in user_cfg:
            cfg["S0"] = default_susceptible(cfg["N"], cfg["E0"], cfg["I0"], cfg["R0"])
        self.config = cfg
        self.N = require_population(cfg["N"])
        self.beta = require_rate("beta", cfg["beta"])
        self.sigma = require_rate("sigma", cfg["sigma"])
        self.gamma = require_rate("gamma", cfg["gamma"])
        self.r = require_in_range("r", require_non_negative("r", cfg["r"]), 0.0, 1000.0)
        self.latent_infectivity = require_in_range(
            "latent_infectivity", cfg["latent_infectivity"], 0.0, 1.0
        )
        self.S0 = require_non_negative("S0", cfg["S0"])
        self.E0 = require_non_negative("E0", cfg["E0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R_init = require_non_negative("R0", cfg["R0"])
        require_initial_conditions(
            self.N, S0=self.S0, E0=self.E0, I0=self.I0, R0=self.R_init
        )
        self.days, self.dt = require_time(cfg["days"], cfg["dt"])
        if self.gamma == 0:
            logger.warning("gamma = 0: recovery disabled; R0 is infinite.")

    def _derivative(self, y):
        """Right-hand side of the SEIR system."""
        S, E, I, _ = y
        force = self.r * self.beta * S * (I + self.latent_infectivity * E) / self.N
        return np.array([
            -force,
            force - self.sigma * E,
            self.sigma * E - self.gamma * I,
            self.gamma * I,
        ])

    def basic_reproduction_number(self):
        """Return R0 = r * beta / gamma (``math.inf`` if gamma is zero)."""
        if self.gamma == 0:
            return math.inf
        return self.r * self.beta / self.gamma

    def run_simulation(self):
        """Run the simulation.

        Returns
        -------
        dict
            ``"S"``, ``"E"``, ``"I"``, ``"R"`` and ``"time"`` arrays (one value per day),
            plus ``"R0_basic"`` (float).
        """
        traj = rk4_integrate(
            self._derivative, [self.S0, self.E0, self.I0, self.R_init], self.days, self.dt
        )
        return {
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number()),
        }
