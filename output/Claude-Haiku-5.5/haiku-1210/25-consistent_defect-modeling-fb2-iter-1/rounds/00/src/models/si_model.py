"""Susceptible-Infectious (SI) model.

Equations:
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""
from __future__ import annotations

import numpy as np

from models.base import integrate_rk4
from models.validation import ParameterValidator, raise_if_invalid

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


class SIModel:
    """Simulator for the SI model."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        errors = ParameterValidator().validate(
            cfg, rate_keys=("beta", "r"), compartment_keys=("S0", "I0"))
        raise_if_invalid(errors)

        self.config = cfg
        self.name = "SI"
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.r = float(cfg["r"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.simulation_days = self.days

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        S, I = y
        new_infections = self.beta * self.r * S * I / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> dict:
        """Integrate the model; returns arrays 'S', 'I' and 'time' (day 0..days)."""
        traj = integrate_rk4(self._rhs, [self.S0, self.I0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": traj[:, 0],
            "I": traj[:, 1],
        }
