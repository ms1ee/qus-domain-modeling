"""SIR (Susceptible-Infectious-Recovered) model with parameter validation."""

from __future__ import annotations

import numpy as np

from .base import BaseModel, complete_susceptible, integrate_rk4
from .validation import ParameterValidator

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


class SIRModel(BaseModel):
    """dS/dt = -beta*S*I/N, dI/dt = beta*S*I/N - gamma*I, dR/dt = gamma*I.

    The basic reproduction number follows the PRD definition R0 = beta/gamma.
    Invalid parameters are rejected in the constructor with a ValueError.
    """

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = {**DEFAULT_CONFIG, **user}
        cfg = complete_susceptible(cfg, user, ("I0", "R0"))
        ParameterValidator().ensure_valid(cfg)
        super().__init__("SIR", int(cfg["N"]), int(cfg["days"]), float(cfg["dt"]))
        self.N = int(cfg["N"])
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.initial_recovered = float(cfg["R0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.basic_reproduction_number = self.beta / self.gamma
        self.config = cfg

    def _derivative(self, state: np.ndarray) -> np.ndarray:
        s, i, _ = state
        infection = self.beta * s * i / self.N
        return np.array([-infection, infection - self.gamma * i, self.gamma * i])

    def run_simulation(self) -> dict:
        """Run the simulation; returns arrays "S", "I", "R" (day 0..days)."""
        history = integrate_rk4(self._derivative,
                                [self.S0, self.I0, self.initial_recovered],
                                self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": history[:, 0],
            "I": history[:, 1],
            "R": history[:, 2],
        }
