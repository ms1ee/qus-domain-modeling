"""SEIR (Susceptible-Exposed-Infectious-Recovered) model.

The force of infection is beta * r * (I + k * E) / N, where k = latent_infectivity
is the relative infectiousness of exposed (incubation-period) individuals.
k = 0 gives the standard SEIR model; k > 0 gives the variant with infectious latency.
"""
from __future__ import annotations

import math

import numpy as np

from models.common import merge_config, rk4_integrate
from models.validation import ParameterValidator

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": None,  # defaults to N - E0 - I0 - R0
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "latent_infectivity": 0.0,
}


class SEIRModel:
    """SEIR model with optional infectiousness during the latent period."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        if cfg["S0"] is None and isinstance(cfg["N"], (int, float)):
            parts = [cfg[k] for k in ("E0", "I0", "R0")]
            if all(isinstance(p, (int, float)) for p in parts):
                cfg["S0"] = cfg["N"] - sum(parts)
        ParameterValidator().ensure_valid(
            cfg,
            rates=("beta", "sigma", "gamma", "r"),
            initial=("S0", "E0", "I0", "R0"),
            bounds={"latent_infectivity": (0.0, 1.0)},
        )
        self.config = cfg
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.r = float(cfg["r"])
        self.S0 = cfg["S0"]
        self.E0 = cfg["E0"]
        self.I0 = cfg["I0"]
        self.R0 = cfg["R0"]
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.latent_infectivity = float(cfg["latent_infectivity"])
        # Basic reproduction number beta*r/gamma (infinite when gamma = 0).
        self.R0_basic = self.beta * self.r / self.gamma if self.gamma > 0 else math.inf

    def run_simulation(self) -> dict:
        """Integrate the SEIR model. Returns S, E, I, R, time and R0_basic."""
        contact = self.beta * self.r
        n = float(self.N)
        sigma, gamma, k = self.sigma, self.gamma, self.latent_infectivity

        def deriv(_t, y):
            s, e, i, _r = y[0], y[1], y[2], y[3]
            force = contact * (i + k * e) / n
            new_infections = force * s
            return np.array([
                -new_infections,
                new_infections - sigma * e,
                sigma * e - gamma * i,
                gamma * i,
            ])

        out = rk4_integrate(deriv, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": out[:, 0].copy(),
            "E": out[:, 1].copy(),
            "I": out[:, 2].copy(),
            "R": out[:, 3].copy(),
            "R0_basic": float(self.R0_basic),
        }
