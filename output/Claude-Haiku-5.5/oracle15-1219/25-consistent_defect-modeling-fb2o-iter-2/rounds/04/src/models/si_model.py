"""Susceptible-Infectious (SI) model."""
from __future__ import annotations

import numpy as np

from models.base import Model, merge_config, rk4_integrate
from validation import validate_or_raise


class SIModel(Model):
    """SI model: dS/dt = -k S I / N, dI/dt = k S I / N with k = beta * r.

    Config keys: N, beta, r, S0, I0, days, dt.
    """

    DEFAULTS = {
        "N": 10000,
        "beta": 0.01,
        "r": 10.0,
        "S0": 9999,
        "I0": 1,
        "days": 200,
        "dt": 0.1,
    }

    def __init__(self, config=None) -> None:
        cfg = merge_config(self.DEFAULTS, config, derived_from=["I0"])
        validate_or_raise("SI", cfg)
        super().__init__("SI", cfg["days"], cfg["dt"])
        self.N = int(round(cfg["N"]))
        self.beta = float(cfg["beta"])
        self.r = float(cfg["r"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.transmission_coefficient = self.beta * self.r

    def _derivative(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI equations."""
        S, I = y
        new_infections = self.transmission_coefficient * S * I / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> dict:
        """Integrate the model; returns arrays S, I (one value per day) and time."""
        states = rk4_integrate(self._derivative, [self.S0, self.I0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": states[:, 0].copy(),
            "I": states[:, 1].copy(),
        }
