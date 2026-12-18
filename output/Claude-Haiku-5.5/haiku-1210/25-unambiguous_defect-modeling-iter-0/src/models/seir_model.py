"""SEIR (Susceptible-Exposed-Infectious-Recovered) epidemic model with optional
infectiousness during the latent (incubation) period."""

import numpy as np

from models.common import (integrate_rk4, require_finite, require_integer,
                           require_non_negative, require_positive)

DAYS_PER_MONTH = 30

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "S0": None,          # defaults to N - E0 - I0 - R0 (PRD: S0 = N - 1)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "months": 6,         # simulation length in months when "days" is not given
    "days": None,
    "dt": 1.0,
    "include_latent_infectiousness": False,
    "latent_infectiousness": 0.5,  # relative infectiousness of exposed individuals
}


class SEIRModel:
    """SEIR model with contact rate r.

    Force of infection: lambda = beta * r * S * (I + eps * E) / N, where eps is the
    relative infectiousness of exposed people (eps = 0 for the standard model).
    dS/dt = -lambda
    dE/dt = lambda - sigma * E
    dI/dt = sigma * E - gamma * I
    dR/dt = gamma * I
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = require_integer("N", cfg["N"], minimum=1)
        self.beta = require_non_negative("beta", cfg["beta"])
        self.sigma = require_positive("sigma", cfg["sigma"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.r = require_non_negative("r", cfg["r"])
        self.E0 = require_non_negative("E0", cfg["E0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R_init = require_non_negative("R0", cfg["R0"])
        if cfg["S0"] is None:
            self.S0 = float(self.N) - self.E0 - self.I0 - self.R_init
        else:
            self.S0 = require_non_negative("S0", cfg["S0"])
        if self.S0 + self.E0 + self.I0 + self.R_init > self.N:
            raise ValueError("S0 + E0 + I0 + R0 must not exceed N")
        self.simulation_months = require_integer("months", cfg["months"], minimum=1)
        if cfg["days"] is None:
            self.days = self.simulation_months * DAYS_PER_MONTH
        else:
            self.days = require_integer("days", cfg["days"], minimum=1)
        self.dt = cfg["dt"]
        require_finite("dt", self.dt)
        self.include_latent_infectiousness = bool(cfg["include_latent_infectiousness"])
        self.latent_infectiousness = require_non_negative(
            "latent_infectiousness", cfg["latent_infectiousness"])

    @property
    def effective_latent_factor(self):
        """Relative infectiousness of exposed individuals actually used in the model."""
        return self.latent_infectiousness if self.include_latent_infectiousness else 0.0

    @property
    def R0_basic(self):
        """Basic reproduction number at the disease-free state.

        R0 = beta * r * (S0 / N) * (eps / sigma + 1 / gamma).
        Without latent infectiousness this reduces to beta * r / gamma.
        """
        eps = self.effective_latent_factor
        return float(self.beta * self.r * (self.S0 / self.N)
                     * (eps / self.sigma + 1.0 / self.gamma))

    def run_simulation(self):
        """Simulate the model and return daily values.

        Returns:
            dict with "time", "S", "E", "I", "R" numpy arrays (length days + 1) and
            "R0_basic" (float).
        """
        population = float(self.N)
        eps = self.effective_latent_factor
        coupling = self.beta * self.r
        sigma = self.sigma
        gamma = self.gamma

        def rhs(y):
            s, e, i, _ = y
            force = coupling * s * (i + eps * e) / population
            progression = sigma * e
            recovery = gamma * i
            return np.array([-force, force - progression, progression - recovery, recovery])

        out = integrate_rk4(rhs, [self.S0, self.E0, self.I0, self.R_init], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": out[:, 0].copy(),
            "E": out[:, 1].copy(),
            "I": out[:, 2].copy(),
            "R": out[:, 3].copy(),
            "R0_basic": self.R0_basic,
        }
