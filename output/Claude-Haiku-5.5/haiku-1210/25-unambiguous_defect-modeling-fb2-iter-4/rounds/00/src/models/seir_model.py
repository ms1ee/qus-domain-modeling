"""Classic SEIR (susceptible-exposed-infectious-recovered) epidemic model."""

import numpy as np

from .numerics import (merge_config, require_days, require_non_negative,
                       require_positive, rk4_integrate)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "contact_rate": 20,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,
    "dt": 0.1,
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR model.

    Force of infection: beta * contact_rate * S * (I + eps * E) / N, where eps
    is ``latent_infectiousness`` (0 means exposed individuals are not
    infectious; 1 means they are as infectious as symptomatic cases).

    Attributes
    ----------
    N : float
        Total population.
    beta, sigma, gamma, contact_rate : float
        Transmission, incubation-to-infection, recovery and contact parameters.
    R0_basic : float
        Basic reproduction number beta * contact_rate / gamma.
    """

    def __init__(self, config=None):
        user = dict(config) if config else {}
        cfg = merge_config(DEFAULT_CONFIG, user)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.sigma = require_positive("sigma", cfg["sigma"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        contact = user["r"] if ("r" in user and "contact_rate" not in user) else cfg["contact_rate"]
        self.contact_rate = require_non_negative("contact_rate", contact)
        self.E0 = require_non_negative("E0", cfg["E0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R0 = require_non_negative("R0", cfg["R0"])
        if "S0" in user:
            self.S0 = require_non_negative("S0", user["S0"])
        else:
            # PRD default: S0 = N - 1 when the population is not given explicitly
            self.S0 = self.N - self.E0 - self.I0 - self.R0
        if self.S0 < 0:
            raise ValueError("initial compartments exceed the population N")
        if self.S0 + self.E0 + self.I0 + self.R0 > self.N * (1 + 1e-9):
            raise ValueError("initial compartments must sum to at most N")
        self.latent_infectiousness = require_non_negative(
            "latent_infectiousness", cfg["latent_infectiousness"])
        if self.latent_infectiousness > 1.0:
            raise ValueError("latent_infectiousness must lie in [0, 1]")
        self.days = require_days(cfg["days"])
        self.dt = require_positive("dt", cfg["dt"])
        self.R0_basic = self.beta * self.contact_rate / self.gamma

    def _derivative(self, y):
        """Right-hand side of the SEIR equations."""
        s, e, i, _ = y
        force = self.beta * self.contact_rate * s * (
            i + self.latent_infectiousness * e) / self.N
        return np.array([
            -force,
            force - self.sigma * e,
            self.sigma * e - self.gamma * i,
            self.gamma * i,
        ])

    def run_simulation(self):
        """Simulate the model.

        Returns
        -------
        dict
            "S", "E", "I", "R": daily arrays; "time": day numbers;
            "R0_basic": basic reproduction number (float).
        """
        y0 = [self.S0, self.E0, self.I0, self.R0]
        states = rk4_integrate(self._derivative, y0, self.days, self.dt)
        return {
            "S": states[:, 0],
            "E": states[:, 1],
            "I": states[:, 2],
            "R": states[:, 3],
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.R0_basic),
        }
