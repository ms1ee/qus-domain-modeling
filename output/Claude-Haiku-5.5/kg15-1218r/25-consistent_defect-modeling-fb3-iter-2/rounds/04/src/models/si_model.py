"""Susceptible-Infectious (SI) epidemic model."""

from __future__ import annotations

import time

import numpy as np

from models.common import integrate_rk4
from models.validation import ParameterValidator

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N."""

    model_name = "SI"

    def __init__(self, config=None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        validator = ParameterValidator()
        validator.validate_si(cfg)
        validator.raise_if_invalid("SI model: ")
        self.config = cfg
        self.N = int(cfg["N"])
        self.beta = float(cfg["beta"])
        self.r = float(cfg["r"])
        self.S0 = int(cfg["S0"])
        self.I0 = int(cfg["I0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.day_count = self.days
        self.runtime_seconds = 0.0

    def _derivatives(self, y: np.ndarray) -> np.ndarray:
        s, i = y
        new_infections = self.beta * self.r * s * i / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> dict:
        """Run the simulation; returns arrays "S" and "I" with one value per day (day 0..days)."""
        start = time.perf_counter()
        traj = integrate_rk4(self._derivatives, [self.S0, self.I0], self.days, self.dt)
        self.runtime_seconds = time.perf_counter() - start
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy()}
