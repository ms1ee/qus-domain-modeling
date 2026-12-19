"""Susceptible-Exposed-Infectious-Recovered (SEIR) model."""
from __future__ import annotations

import numpy as np

from models.base import Model, merge_config, rk4_integrate
from validation import validate_or_raise


class SEIRModel(Model):
    """SEIR model with contact-based transmission.

    Force of infection = beta * r * S * (I + latent_infectivity * E) / N.
    latent_infectivity = 0 means exposed individuals are not infectious; 1 means
    they transmit exactly like infectious individuals.
    Config keys: N, beta, sigma, gamma, r, S0, E0, I0, R0, days, dt,
    latent_infectivity (optional, default 0).
    """

    DEFAULTS = {
        "N": 10000,
        "beta": 0.03,
        "sigma": 0.1,
        "gamma": 0.1,
        "r": 20.0,
        "S0": 9999,
        "E0": 0,
        "I0": 1,
        "R0": 0,
        "days": 160,
        "dt": 0.1,
        "latent_infectivity": 0.0,
    }

    def __init__(self, config=None) -> None:
        cfg = merge_config(self.DEFAULTS, config, derived_from=["E0", "I0", "R0"])
        validate_or_raise("SEIR", cfg)
        latent = float(cfg["latent_infectivity"])
        if not 0.0 <= latent <= 1.0:
            raise ValueError("latent_infectivity must lie within [0, 1]")
        super().__init__("SEIR", cfg["days"], cfg["dt"])
        self.N = int(round(cfg["N"]))
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.r = float(cfg["r"])
        self.S0 = float(cfg["S0"])
        self.E0 = float(cfg["E0"])
        self.I0 = float(cfg["I0"])
        self.R0 = float(cfg["R0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.latent_infectivity = latent
        self.basic_reproduction_number = (self.beta * self.r / self.gamma
                                          if self.gamma > 0 else float("inf"))

    def _derivative(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SEIR equations."""
        S, E, I, R = y
        force = self.beta * self.r * S * (I + self.latent_infectivity * E) / self.N
        progression = self.sigma * E
        recovery = self.gamma * I
        return np.array([-force, force - progression, progression - recovery, recovery])

    def run_simulation(self) -> dict:
        """Integrate the model; returns arrays S, E, I, R, time and R0_basic."""
        states = rk4_integrate(self._derivative,
                               [self.S0, self.E0, self.I0, self.R0],
                               self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": states[:, 0].copy(),
            "E": states[:, 1].copy(),
            "I": states[:, 2].copy(),
            "R": states[:, 3].copy(),
            "R0_basic": float(self.basic_reproduction_number),
        }
