"""Susceptible-Exposed-Infectious-Recovered (SEIR) model with contact rate."""

import math

import numpy as np

from models.base import (
    integrate_ode,
    require_non_negative,
    require_positive,
    validate_time_settings,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "S0": None,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,
    "dt": 1.0,
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR model with force of infection beta * r * S * (I + c * E) / N.

    The parameter ``latent_infectiousness`` (c) allows exposed individuals to
    transmit during the incubation period. c = 0 gives the classic SEIR model.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.sigma = require_non_negative("sigma", cfg["sigma"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.r = require_non_negative("r", cfg["r"])
        self.latent_infectiousness = require_non_negative(
            "latent_infectiousness", cfg["latent_infectiousness"]
        )
        self.E0 = require_non_negative("E0", cfg["E0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R_init = require_non_negative("R0", cfg["R0"])
        if cfg["S0"] is None:
            self.S0 = self.N - self.E0 - self.I0 - self.R_init
        else:
            self.S0 = require_non_negative("S0", cfg["S0"])
        if self.S0 < 0:
            raise ValueError("initial compartments exceed the total population N")
        if self.S0 + self.E0 + self.I0 + self.R_init > self.N * (1.0 + 1e-12):
            raise ValueError("initial compartments exceed the total population N")
        self.days, self.dt = validate_time_settings(cfg["days"], cfg["dt"])

    def basic_reproduction_number(self):
        """Return R0 = beta * r * (1/gamma + c/sigma)."""
        k = self.beta * self.r
        if k == 0:
            return 0.0
        infectious_term = math.inf if self.gamma == 0 else 1.0 / self.gamma
        if self.latent_infectiousness == 0:
            latent_term = 0.0
        elif self.sigma == 0:
            latent_term = math.inf
        else:
            latent_term = self.latent_infectiousness / self.sigma
        return k * (infectious_term + latent_term)

    def _rhs(self, y):
        """Right-hand side of the SEIR equations."""
        susceptible, exposed, infected, _recovered = y
        force = self.beta * self.r * susceptible * (
            infected + self.latent_infectiousness * exposed
        ) / self.N
        progression = self.sigma * exposed
        recovery = self.gamma * infected
        return np.array(
            [-force, force - progression, progression - recovery, recovery]
        )

    def run_simulation(self):
        """Run the simulation.

        Returns
        -------
        dict
            ``"S"``, ``"E"``, ``"I"``, ``"R"``, ``"time"`` (days) as arrays and
            ``"R0_basic"`` as float.
        """
        trajectory = integrate_ode(
            self._rhs,
            [self.S0, self.E0, self.I0, self.R_init],
            self.days,
            self.dt,
        )
        return {
            "S": trajectory[:, 0].copy(),
            "E": trajectory[:, 1].copy(),
            "I": trajectory[:, 2].copy(),
            "R": trajectory[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number()),
        }
