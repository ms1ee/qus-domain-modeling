"""SI (Susceptible-Infectious) epidemic model."""

from __future__ import annotations

import numpy as np

from models.base import BaseModel
from validation import ParameterValidator


class SIModel(BaseModel):
    """SI model with mass-action transmission.

    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
    """

    name = "SI"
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
        super().__init__(config)
        errors = ParameterValidator().validate("SI", self.config)
        ParameterValidator.raise_for_errors(errors)
        self.validation_warnings = [str(e) for e in errors]
        cfg = self.config
        self.N = float(cfg["N"])
        self.beta = float(cfg["beta"])
        self.r = float(cfg["r"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.population_size = int(cfg["N"])
        self.time_steps = self.days

    def _rhs(self, t: float, y: np.ndarray) -> np.ndarray:
        S, I = y
        new_infections = self.beta * self.r * S * I / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> dict:
        """Integrate the model; returns arrays "S" and "I" (one value per day, day 0..days)."""
        trajectory = self.integrate(self._rhs, [self.S0, self.I0], self.days, self.dt)
        return {"S": trajectory[:, 0].copy(), "I": trajectory[:, 1].copy()}
