"""SI (Susceptible-Infectious) model with contact-based transmission."""

from __future__ import annotations

import numpy as np

from .base import BaseModel, complete_susceptible, integrate_rk4
from .validation import ParameterValidator

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel(BaseModel):
    """dS/dt = -beta*r*S*I/N,  dI/dt = beta*r*S*I/N.

    beta is the per-contact transmission probability, r the contact rate.
    """

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = {**DEFAULT_CONFIG, **user}
        cfg = complete_susceptible(cfg, user, ("I0",))
        ParameterValidator().ensure_valid(cfg)
        super().__init__("SI", int(cfg["N"]), int(cfg["days"]), float(cfg["dt"]))
        self.N = int(cfg["N"])
        self.beta = float(cfg["beta"])
        self.r = float(cfg["r"])
        self.contact_rate = self.r
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.config = cfg

    def _derivative(self, state: np.ndarray) -> np.ndarray:
        s, i = state
        infection = self.beta * self.contact_rate * s * i / self.N
        return np.array([-infection, infection])

    def run_simulation(self) -> dict:
        """Run the simulation; returns arrays "S" and "I" (one value per day, day 0..days)."""
        history = integrate_rk4(self._derivative, [self.S0, self.I0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": history[:, 0],
            "I": history[:, 1],
        }
