"""Susceptible-Exposed-Infectious-Recovered (SEIR) model."""

import numpy as np

from models.common import (check_population, integrate_rk4,
                           require_nonnegative, require_positive,
                           validate_time_settings)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,            # incubation-to-infection rate
    "gamma": 0.1,            # recovery rate
    "r": 20.0,               # contact rate
    "S0": None,              # None -> N - E0 - I0 - R0
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,
    "dt": 1.0,
    # Fraction of infectiousness of exposed individuals (0 = none).
    "latent_infectivity": 0.0,
}


class SEIRModel:
    """SEIR model with optional infectiousness during the latent period.

    dS = -lam*S*(I + k*E), dE = lam*S*(I + k*E) - sigma*E,
    dI = sigma*E - gamma*I, dR = gamma*I, with lam = beta*r/N and
    k = latent_infectivity.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.config = cfg
        self.N = require_positive("N", cfg["N"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.sigma = require_positive("sigma", cfg["sigma"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.r = require_nonnegative("r", cfg["r"])
        self.latent_infectivity = require_nonnegative(
            "latent_infectivity", cfg["latent_infectivity"])
        self.E0 = require_nonnegative("E0", cfg["E0"])
        self.I0 = require_nonnegative("I0", cfg["I0"])
        self.R0 = require_nonnegative("R0", cfg["R0"])
        s0 = (cfg["S0"] if cfg["S0"] is not None
              else self.N - self.E0 - self.I0 - self.R0)
        self.S0 = require_nonnegative("S0", s0)
        check_population(self.N, {"S": self.S0, "E": self.E0,
                                  "I": self.I0, "R": self.R0})
        self.days, self.dt = validate_time_settings(cfg["days"], cfg["dt"])

    @property
    def basic_reproduction_number(self):
        """Basic reproduction number beta*r*(1/gamma + k/sigma)."""
        return self.beta * self.r * (1.0 / self.gamma
                                     + self.latent_infectivity / self.sigma)

    def run_simulation(self):
        """Integrate the model and return S, E, I, R, time and R0_basic."""
        lam = self.beta * self.r / self.N
        k = self.latent_infectivity
        sigma, gamma = self.sigma, self.gamma

        def derivative(y):
            s, e, i, _ = y
            infection = lam * s * (i + k * e)
            return np.array([-infection,
                             infection - sigma * e,
                             sigma * e - gamma * i,
                             gamma * i])

        trajectory = integrate_rk4(derivative,
                                   [self.S0, self.E0, self.I0, self.R0],
                                   self.days, self.dt)
        return {
            "S": trajectory[:, 0].copy(),
            "E": trajectory[:, 1].copy(),
            "I": trajectory[:, 2].copy(),
            "R": trajectory[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
