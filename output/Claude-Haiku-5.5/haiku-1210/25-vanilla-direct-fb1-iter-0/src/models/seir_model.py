"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations (contact rate r multiplies the transmission rate beta):
    force = beta * r * S * (I + eps * E) / N
    dS/dt = -force
    dE/dt =  force - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

eps (``latent_infectiousness``) is 0 for the standard SEIR model where exposed
individuals are not infectious, and can be set to a positive value to study
infectiousness during the incubation period.

Basic reproduction number:
    R0 = beta * r * (eps / sigma + 1 / gamma)   (reduces to beta*r/gamma when eps=0)
"""
from __future__ import annotations

import numpy as np

from models.numerics import integrate_daily
from models.validation import (
    check_initial_conditions,
    check_population,
    check_rate,
    check_time,
    require_number,
)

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
    "dt": 1.0,
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR model with optional infectiousness during the latent period."""

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user)
        if "S0" not in user:
            # Default S0 = N - E0 - I0 - R0 so that the population is conserved.
            cfg["S0"] = cfg["N"] - cfg["E0"] - cfg["I0"] - cfg["R0"]
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.sigma = cfg["sigma"]
        self.gamma = cfg["gamma"]
        self.r = cfg["r"]
        self.S0 = cfg["S0"]
        self.E0 = cfg["E0"]
        self.I0 = cfg["I0"]
        self.R_init = cfg["R0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self.latent_infectiousness = cfg["latent_infectiousness"]
        self.R0_basic = None
        self.validate_parameters()

    def validate_parameters(self):
        """Check all parameters; raise ValueError with a specific message."""
        self.N = check_population(self.N)
        self.beta = check_rate("transmission rate beta", self.beta)
        self.sigma = require_number(
            "incubation-to-infection rate sigma", self.sigma,
            minimum=0.0, strict=True, maximum=100.0,
        )
        self.gamma = require_number(
            "recovery rate gamma", self.gamma,
            minimum=0.0, strict=True, maximum=100.0,
        )
        self.r = check_rate("contact rate r", self.r, maximum=1e4)
        self.latent_infectiousness = require_number(
            "latent_infectiousness", self.latent_infectiousness,
            minimum=0.0, maximum=1.0,
        )
        initial = check_initial_conditions(
            self.N,
            {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R_init},
            require_total=True,
        )
        self.S0 = initial["S0"]
        self.E0 = initial["E0"]
        self.I0 = initial["I0"]
        self.R_init = initial["R0"]
        self.days, self.dt = check_time(self.days, self.dt)
        self.R0_basic = self.beta * self.r * (
            self.latent_infectiousness / self.sigma + 1.0 / self.gamma
        )
        return True

    def run_simulation(self) -> dict:
        """Integrate the SEIR equations.

        Returns:
            Dict with numpy arrays "S", "E", "I", "R", "time" (days 0..days)
            and float "R0_basic".
        """
        self.validate_parameters()
        contact = self.beta * self.r
        population = self.N
        sigma, gamma = self.sigma, self.gamma
        eps = self.latent_infectiousness

        def rhs(_t, y):
            s, e, i, _r = y
            force = contact * s * (i + eps * e) / population
            progression = sigma * e
            recovery = gamma * i
            return np.array([-force, force - progression, progression - recovery, recovery])

        out = integrate_daily(
            rhs, [self.S0, self.E0, self.I0, self.R_init], self.days, self.dt
        )
        return {
            "S": out[:, 0],
            "E": out[:, 1],
            "I": out[:, 2],
            "R": out[:, 3],
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.R0_basic),
        }
