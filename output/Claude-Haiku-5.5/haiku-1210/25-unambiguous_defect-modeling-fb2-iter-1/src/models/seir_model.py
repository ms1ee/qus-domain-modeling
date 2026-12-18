"""SEIR (Susceptible-Exposed-Infectious-Recovered) model.

The force of infection is beta * r * (I + latent_infectivity * E) * S / N, so
``latent_infectivity`` = 0 gives the standard model without infectiousness in
the incubation (exposed) period, and a positive value gives the variant in
which exposed individuals can transmit the disease.
"""

import numpy as np

from models.numerics import (
    integrate_euler,
    require_non_negative,
    require_positive_finite,
    require_positive_int,
    steps_per_day,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": None,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,
    "dt": 0.1,
    "latent_infectivity": 0.0,
}


class SEIRModel:
    """SEIR model with contact rate r and transmission probability beta."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.N = require_positive_finite("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.sigma = require_positive_finite("sigma", cfg["sigma"])
        self.gamma = require_positive_finite("gamma", cfg["gamma"])
        self.r = require_non_negative("r", cfg["r"])
        self.E0 = require_non_negative("E0", cfg["E0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R0 = require_non_negative("R0", cfg["R0"])
        self.latent_infectivity = require_non_negative(
            "latent_infectivity", cfg["latent_infectivity"]
        )
        if cfg["S0"] is None:
            self.S0 = self.N - self.E0 - self.I0 - self.R0
        else:
            self.S0 = require_non_negative("S0", cfg["S0"])
        self.days = require_positive_int("days", cfg["days"])
        self.dt = require_positive_finite("dt", cfg["dt"])
        steps_per_day(self.dt)
        total = self.S0 + self.E0 + self.I0 + self.R0
        if total > self.N * (1.0 + 1e-9):
            raise ValueError(f"initial compartments ({total}) must not exceed N ({self.N})")

    @property
    def basic_reproduction_number(self):
        """R0 = beta * r * (latent_infectivity / sigma + 1 / gamma)."""
        return self.beta * self.r * (
            self.latent_infectivity / self.sigma + 1.0 / self.gamma
        )

    def run_simulation(self):
        """Integrate the model.

        Returns a dict with arrays "S", "E", "I", "R" and "time" (one value per
        day from day 0 to day ``days``), plus the float "R0_basic".
        """
        k = self.beta * self.r / self.N
        sigma, gamma, eps = self.sigma, self.gamma, self.latent_infectivity

        def rhs(state):
            s, e, i, _r = state
            force = k * s * (i + eps * e)
            return np.array([
                -force,
                force - sigma * e,
                sigma * e - gamma * i,
                gamma * i,
            ])

        trajectory = integrate_euler(
            rhs, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt
        )
        return {
            "S": trajectory[:, 0].copy(),
            "E": trajectory[:, 1].copy(),
            "I": trajectory[:, 2].copy(),
            "R": trajectory[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
