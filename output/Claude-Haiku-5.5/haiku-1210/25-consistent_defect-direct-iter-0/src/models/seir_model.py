"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations:
    force = beta * r * S * (I + eps * E) / N     (eps = latent_infectiousness)
    dS/dt = -force
    dE/dt =  force - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

With eps = 0 exposed individuals are not infectious (standard SEIR).
"""

import math

import numpy as np

from models._integrator import integrate
from models._validation import (
    check_initial_conditions,
    check_population,
    check_rate,
    check_time,
    derive_susceptible,
    raise_if_errors,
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
    "days": 160,
    "dt": 1.0,
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR epidemic model with optional infectiousness during incubation."""

    def __init__(self, config=None):
        user = dict(config) if config else {}
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user)
        derive_susceptible(cfg, user, ["E0", "I0", "R0"])
        self.config = cfg
        self._load()
        self.validate()

    def _load(self):
        """Copy configuration values to attributes with the same names."""
        for key in DEFAULT_CONFIG:
            setattr(self, key, self.config[key])

    def validate(self):
        """Raise ValueError if any parameter is invalid."""
        errors = []
        check_population(self.N, errors)
        check_rate("beta", self.beta, errors)
        check_rate("sigma", self.sigma, errors)
        check_rate("gamma", self.gamma, errors)
        check_rate("r", self.r, errors)
        check_rate("latent_infectiousness", self.latent_infectiousness, errors, upper=1.0)
        check_time(self.days, self.dt, errors)
        check_initial_conditions(
            {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0},
            self.N,
            errors,
        )
        raise_if_errors(errors, "SEIRModel")

    def basic_reproduction_number(self):
        """Return R0 = beta * r / gamma (inf when gamma = 0)."""
        if self.gamma == 0:
            return math.inf if self.beta * self.r > 0 else 0.0
        return float(self.beta * self.r) / float(self.gamma)

    def _rhs(self, y):
        """Right-hand side of the SEIR system."""
        S, E, I, _ = y
        force = self.beta * self.r * S * (I + self.latent_infectiousness * E) / self.N
        return np.array([
            -force,
            force - self.sigma * E,
            self.sigma * E - self.gamma * I,
            self.gamma * I,
        ])

    def run_simulation(self):
        """Run the simulation and return daily S, E, I, R arrays."""
        self.validate()
        y0 = np.array([self.S0, self.E0, self.I0, self.R0], dtype=float)
        y = integrate(self._rhs, y0, int(self.days), float(self.dt))
        return {
            "time": np.arange(int(self.days) + 1, dtype=float),
            "S": y[:, 0].copy(),
            "E": y[:, 1].copy(),
            "I": y[:, 2].copy(),
            "R": y[:, 3].copy(),
            "R0_basic": self.basic_reproduction_number(),
        }
