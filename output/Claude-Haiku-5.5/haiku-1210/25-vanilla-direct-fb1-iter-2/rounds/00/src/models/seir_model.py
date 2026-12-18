"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Dynamics:
    dS/dt = -beta * r * S * (I + c * E) / N
    dE/dt = beta * r * S * (I + c * E) / N - sigma * E
    dI/dt = sigma * E - gamma * I
    dR/dt = gamma * I
``c`` (config key ``latent_infectiousness``, default 0) is the relative infectiousness
of exposed individuals during the incubation period.  With c = 0 the classic SEIR
model is recovered.  The basic reproduction number is R0 = beta * r * (c/sigma + 1/gamma).
"""

import numpy as np

from models.numerics import integrate_rk4
from validation import (
    require_finite_number,
    require_positive,
    require_probability,
    require_rate,
    validate_initial_conditions,
    validate_population,
    validate_time_parameters,
)

DEFAULT_SEIR_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR model integrated with a fixed-step RK4 scheme."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_SEIR_CONFIG)
        if config:
            cfg.update(config)
        self.config = cfg
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.sigma = cfg["sigma"]
        self.gamma = cfg["gamma"]
        self.r = cfg["r"]
        self.S0 = cfg["S0"]
        self.E0 = cfg["E0"]
        self.I0 = cfg["I0"]
        self.R0 = cfg["R0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self.latent_infectiousness = cfg.get("latent_infectiousness", 0.0)
        self._validate()

    def _validate(self):
        """Validate all parameters; raises ValueError describing the first problem."""
        self.N = validate_population(self.N)
        self.beta = require_rate("transmission rate beta", self.beta)
        self.sigma = require_rate("incubation-to-infection rate sigma", self.sigma)
        self.gamma = require_rate("recovery rate gamma", self.gamma)
        if self.gamma == 0:
            raise ValueError("recovery rate gamma must be greater than 0 (gamma = 0 is invalid)")
        self.r = require_rate("contact rate r", self.r)
        self.latent_infectiousness = require_probability(
            "latent infectiousness", self.latent_infectiousness
        )
        validate_initial_conditions(
            self.N, {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0}
        )
        self.days, self.dt = validate_time_parameters(self.days, self.dt)

    def basic_reproduction_number(self):
        """Return the basic reproduction number R0 for the current parameters."""
        c = self.latent_infectiousness
        return self.beta * self.r * (c / self.sigma + 1.0 / self.gamma) if self.sigma > 0 \
            else float("inf")

    def _derivatives(self, y):
        """Right-hand side of the SEIR equations."""
        S, E, I, R = y
        new_infections = self.beta * self.r * S * (I + self.latent_infectiousness * E) / self.N
        return np.array([
            -new_infections,
            new_infections - self.sigma * E,
            self.sigma * E - self.gamma * I,
            self.gamma * I,
        ])

    def run_simulation(self):
        """Run the simulation; returns daily arrays for S, E, I, R and time, plus R0_basic."""
        self._validate()
        y0 = np.array([self.S0, self.E0, self.I0, self.R0], dtype=float)
        trajectory = integrate_rk4(self._derivatives, y0, self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": trajectory[:, 0],
            "E": trajectory[:, 1],
            "I": trajectory[:, 2],
            "R": trajectory[:, 3],
            "R0_basic": float(self.basic_reproduction_number()),
        }
