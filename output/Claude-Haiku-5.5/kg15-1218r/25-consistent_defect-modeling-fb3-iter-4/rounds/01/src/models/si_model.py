"""Classic SI (Susceptible-Infectious) model."""
from __future__ import annotations

import numpy as np

from .base import EpidemicModel, integrate_daily, require_non_negative

SI_DEFAULTS = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel(EpidemicModel):
    """SI model: dS/dt = -r*beta*S*I/N, dI/dt = r*beta*S*I/N."""

    def __init__(self, config=None) -> None:
        cfg = dict(SI_DEFAULTS)
        cfg.update(config or {})
        self.N = float(cfg["N"])
        if self.N <= 0:
            raise ValueError(f"total population N must be positive, got {self.N}")
        self.beta = require_non_negative("beta", cfg["beta"])
        self.r = require_non_negative("r", cfg["r"])
        self.S0 = require_non_negative("S0", cfg["S0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        super().__init__("SI", cfg["days"], cfg["dt"])

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        s, i = y
        new_infections = self.r * self.beta * s * i / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> dict:
        """Integrate the model; returns arrays S, I and time (one value per day)."""
        traj = integrate_daily(self._rhs, [self.S0, self.I0], self.simulation_days, self.time_step)
        return {
            "time": np.arange(self.simulation_days + 1, dtype=float),
            "S": traj[:, 0],
            "I": traj[:, 1],
        }
