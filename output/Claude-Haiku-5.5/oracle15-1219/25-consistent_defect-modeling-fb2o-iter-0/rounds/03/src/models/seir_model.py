"""SEIR (Susceptible-Exposed-Infectious-Recovered) epidemic model."""

from __future__ import annotations

import math

import numpy as np

from models.base import BaseModel
from validation import ParameterValidator


class SEIRModel(BaseModel):
    """SEIR model with contact rate r.

    lambda = beta * r * S * (I [+ E if infectious_in_latent]) / N
    dS/dt = -lambda
    dE/dt = lambda - sigma * E
    dI/dt = sigma * E - gamma * I
    dR/dt = gamma * I
    """

    name = "SEIR"
    DEFAULTS = {
        "N": 10000,
        "beta": 0.03,
        "sigma": 0.1,
        "gamma": 0.1,
        "r": 20.0,
        "S0": None,
        "E0": 0,
        "I0": 1,
        "R0": 0,
        "days": 160,
        "dt": 0.1,
        "infectious_in_latent": False,
    }

    def __init__(self, config=None) -> None:
        super().__init__(config)
        self.derive_susceptible(self.config, ["E0", "I0", "R0"])
        errors = ParameterValidator().validate("SEIR", self.config)
        ParameterValidator.raise_for_errors(errors)
        self.validation_warnings = [str(e) for e in errors]
        cfg = self.config
        self.N = float(cfg["N"])
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.r = float(cfg["r"])
        self.S0 = float(cfg["S0"])
        self.E0 = float(cfg["E0"])
        self.I0 = float(cfg["I0"])
        self.R0_initial = float(cfg["R0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.infectious_in_latent = bool(cfg["infectious_in_latent"])
        self.population_size = int(cfg["N"])
        self.time_steps = self.days
        # Basic reproduction number beta * r / gamma (infinite when gamma = 0).
        self.r0_basic = (self.beta * self.r / self.gamma
                         if self.gamma > 0 else math.inf)

    def _rhs(self, t: float, y: np.ndarray) -> np.ndarray:
        S, E, I, _R = y
        infectious = I + (E if self.infectious_in_latent else 0.0)
        new_infections = self.beta * self.r * S * infectious / self.N
        return np.array([
            -new_infections,
            new_infections - self.sigma * E,
            self.sigma * E - self.gamma * I,
            self.gamma * I,
        ])

    def run_simulation(self) -> dict:
        """Integrate the model; returns S, E, I, R, time and R0_basic."""
        y0 = [self.S0, self.E0, self.I0, self.R0_initial]
        trajectory = self.integrate(self._rhs, y0, self.days, self.dt)
        return {
            "S": trajectory[:, 0].copy(),
            "E": trajectory[:, 1].copy(),
            "I": trajectory[:, 2].copy(),
            "R": trajectory[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.r0_basic),
        }
