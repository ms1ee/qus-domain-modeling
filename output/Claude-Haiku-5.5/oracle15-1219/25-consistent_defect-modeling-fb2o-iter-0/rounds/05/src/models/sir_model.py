"""SIR (Susceptible-Infectious-Recovered) epidemic model."""

from __future__ import annotations

import math

import numpy as np

from models.base import BaseModel
from validation import ParameterValidator


class SIRModel(BaseModel):
    """SIR model.

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

    The basic reproduction number is reported as beta / gamma (PRD definition).
    gamma = 0 is a valid configuration: recovery is disabled, the model reduces
    to the SI model, and R0 is reported as infinity (no division by zero).
    """

    name = "SIR"
    DEFAULTS = {
        "N": 10000,
        "beta": 0.05,
        "gamma": 0.1,
        "S0": None,
        "I0": 1,
        "R0": 0,
        "days": 100,
        "dt": 0.1,
    }

    def __init__(self, config=None) -> None:
        super().__init__(config)
        self.derive_susceptible(self.config, ["I0", "R0"])
        errors = ParameterValidator().validate("SIR", self.config)
        ParameterValidator.raise_for_errors(errors)
        # gamma = 0 is explicitly valid (SI-equivalent); it is not an anomaly.
        self.validation_warnings = [str(e) for e in errors
                                    if e.parameter_name != "gamma" or e.severity != "warning"]
        cfg = self.config
        self.N = float(cfg["N"])
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.R0_initial = float(cfg["R0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.population_size = int(cfg["N"])
        self.time_steps = self.days
        self.is_si_equivalent = self.gamma == 0
        self.basic_reproduction_number = (self.beta / self.gamma
                                          if self.gamma > 0 else math.inf)

    def _rhs(self, t: float, y: np.ndarray) -> np.ndarray:
        S, I, _R = y
        infection = self.beta * S * I / self.N
        recovery = self.gamma * I
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self) -> dict:
        """Integrate the model; returns arrays "S", "I", "R" (day 0..days)."""
        y0 = [self.S0, self.I0, self.R0_initial]
        trajectory = self.integrate(self._rhs, y0, self.days, self.dt)
        return {
            "S": trajectory[:, 0].copy(),
            "I": trajectory[:, 1].copy(),
            "R": trajectory[:, 2].copy(),
        }
