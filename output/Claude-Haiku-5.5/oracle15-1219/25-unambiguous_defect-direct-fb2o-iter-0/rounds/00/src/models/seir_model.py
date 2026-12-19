"""SEIR (Susceptible-Exposed-Infectious-Recovered) model."""

import numpy as np

from models.ode_utils import (
    check_population,
    merge_config,
    require_days,
    require_dt,
    require_non_negative,
    require_positive,
    rk4_integrate,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,
    "dt": 1.0,
    "latent_infectivity": 0.0,
}


class SEIRModel:
    """SEIR model with transmission beta*r*S*(I + eps*E)/N.

    ``eps`` (config key ``latent_infectivity``) is the relative infectiousness
    of exposed individuals during the incubation period; 0 means that exposed
    people are not infectious. The config key ``R0`` is the initial number of
    recovered individuals.
    """

    def __init__(self, config=None):
        user = dict(config) if config else {}
        cfg = merge_config(DEFAULT_CONFIG, user)
        self.config = cfg
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("transmission rate beta", cfg["beta"])
        self.sigma = require_non_negative("incubation-to-infection rate sigma", cfg["sigma"])
        self.gamma = require_positive("recovery rate gamma", cfg["gamma"])
        self.contact_rate = require_non_negative("contact rate r", cfg["r"])
        self.latent_infectivity = require_non_negative(
            "latent_infectivity", cfg["latent_infectivity"]
        )
        self.E0 = require_non_negative("E0", cfg["E0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R0_init = require_non_negative("R0 (initial recovered)", cfg["R0"])
        if "S0" in user:
            self.S0 = require_non_negative("S0", user["S0"])
        else:
            self.S0 = self.N - self.E0 - self.I0 - self.R0_init
        self.days = require_days(cfg["days"])
        self.dt = require_dt(cfg["dt"])
        check_population(
            self.N,
            {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0_init},
        )

    def basic_reproduction_number(self):
        """Return R0 = beta * r / gamma."""
        return self.beta * self.contact_rate / self.gamma

    def _deriv(self, y):
        """Right-hand side of the SEIR equations."""
        S, E, I, _ = y
        force = self.beta * self.contact_rate * S * (I + self.latent_infectivity * E) / self.N
        return np.array(
            [
                -force,
                force - self.sigma * E,
                self.sigma * E - self.gamma * I,
                self.gamma * I,
            ]
        )

    def run_simulation(self):
        """Integrate the model and return daily S, E, I, R and time arrays.

        The dictionary also contains ``R0_basic`` (float).
        """
        out = rk4_integrate(
            self._deriv,
            [self.S0, self.E0, self.I0, self.R0_init],
            self.days,
            self.dt,
        )
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": out[:, 0].copy(),
            "E": out[:, 1].copy(),
            "I": out[:, 2].copy(),
            "R": out[:, 3].copy(),
            "R0_basic": float(self.basic_reproduction_number()),
        }
