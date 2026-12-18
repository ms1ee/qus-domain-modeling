"""Susceptible-Exposed-Infectious-Recovered (SEIR) model."""

import numpy as np

from models.common import rk4_integrate
from validation import (
    require_days,
    require_nonnegative,
    require_population_balance,
    require_positive,
    require_probability,
    require_time_step,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "contact_rate": 20.0,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,
    "dt": 0.1,
    "latent_infectious": False,
    "latent_infectiousness": 0.5,
}


class SEIRModel:
    """SEIR model with force of infection beta*contact_rate*(I + f*E)/N.

    ``latent_infectious`` switches on infectiousness of exposed individuals,
    weighted by ``latent_infectiousness`` (f). The basic reproduction number is
    ``beta * contact_rate / gamma``.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = require_positive("N", cfg["N"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.sigma = require_nonnegative("sigma", cfg["sigma"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.contact_rate = require_nonnegative("contact_rate", cfg["contact_rate"])
        self.S0 = require_nonnegative("S0", cfg["S0"])
        self.E0 = require_nonnegative("E0", cfg["E0"])
        self.I0 = require_nonnegative("I0", cfg["I0"])
        self.initial_recovered = require_nonnegative("R0", cfg["R0"])
        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])
        self.latent_infectious = bool(cfg["latent_infectious"])
        self.latent_infectiousness = require_probability(
            "latent_infectiousness", cfg["latent_infectiousness"])
        require_population_balance(self.N, {
            "S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.initial_recovered})
        self.basic_reproduction_number = self.beta * self.contact_rate / self.gamma

    def run_simulation(self):
        """Integrate and return ``S, E, I, R, time`` arrays plus ``R0_basic``."""
        weight = self.latent_infectiousness if self.latent_infectious else 0.0

        def deriv(y):
            S, E, I, _R = y
            pressure = I + weight * E
            new_infections = self.beta * self.contact_rate * S * pressure / self.N
            return np.array([
                -new_infections,
                new_infections - self.sigma * E,
                self.sigma * E - self.gamma * I,
                self.gamma * I,
            ])

        y0 = [self.S0, self.E0, self.I0, self.initial_recovered]
        out = rk4_integrate(deriv, y0, self.days, self.dt)
        return {
            "S": out[:, 0].copy(),
            "E": out[:, 1].copy(),
            "I": out[:, 2].copy(),
            "R": out[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
