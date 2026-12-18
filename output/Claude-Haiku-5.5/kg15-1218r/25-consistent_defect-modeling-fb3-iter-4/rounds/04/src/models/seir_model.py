"""Standard SEIR (Susceptible-Exposed-Infectious-Recovered) model."""
from __future__ import annotations

import math

import numpy as np

from .base import EpidemicModel, integrate_daily, require_non_negative

SEIR_DEFAULTS = {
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
    "infectious_in_latent": False,
}


class SEIRModel(EpidemicModel):
    """SEIR model with force of infection lambda = r*beta*(I [+ E]) / N.

    If infectious_in_latent is True, exposed individuals also transmit.
    S0 defaults to N - E0 - I0 - R0 (i.e. N-1 for the PRD parameters).
    """

    def __init__(self, config=None) -> None:
        cfg = dict(SEIR_DEFAULTS)
        cfg.update(config or {})
        self.N = float(cfg["N"])
        if self.N <= 0:
            raise ValueError(f"total population N must be positive, got {self.N}")
        self.beta = require_non_negative("beta", cfg["beta"])
        self.sigma = require_non_negative("sigma", cfg["sigma"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.r = require_non_negative("r", cfg["r"])
        self.E0 = require_non_negative("E0", cfg["E0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R0 = require_non_negative("R0", cfg["R0"])
        if cfg.get("S0") is None:
            self.S0 = self.N - self.E0 - self.I0 - self.R0
        else:
            self.S0 = require_non_negative("S0", cfg["S0"])
        self.infectious_in_latent = bool(cfg["infectious_in_latent"])
        super().__init__("SEIR", cfg["days"], cfg["dt"])

        total = self.S0 + self.E0 + self.I0 + self.R0
        if abs(total - self.N) > 1e-6 * self.N:
            raise ValueError(f"S0+E0+I0+R0 = {total} must equal N = {self.N}")

        # Guarded division: gamma=0 gives an infinite basic reproduction number.
        self.basic_reproduction_number = (
            self.r * self.beta / self.gamma if self.gamma > 0 else math.inf
        )

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        s, e, i, _ = y
        infectious_pool = i + (e if self.infectious_in_latent else 0.0)
        infection = self.r * self.beta * s * infectious_pool / self.N
        e_to_i = self.sigma * e
        recovery = self.gamma * i
        return np.array([-infection, infection - e_to_i, e_to_i - recovery, recovery])

    def run_simulation(self) -> dict:
        """Integrate the model; returns arrays S, E, I, R, time and the float R0_basic."""
        traj = integrate_daily(
            self._rhs, [self.S0, self.E0, self.I0, self.R0], self.simulation_days, self.time_step
        )
        return {
            "time": np.arange(self.simulation_days + 1, dtype=float),
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "R0_basic": float(self.basic_reproduction_number),
        }
