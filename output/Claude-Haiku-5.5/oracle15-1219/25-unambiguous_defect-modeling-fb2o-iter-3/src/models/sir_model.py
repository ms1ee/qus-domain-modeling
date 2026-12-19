"""Susceptible-Infectious-Recovered (SIR) model."""
from __future__ import annotations

import numpy as np

from models.base_model import (
    EpidemicModel,
    integrate_ode,
    merge_config,
    resolve_susceptible,
    validate_non_negative,
    validate_positive,
)

# Default parameters of the SIR model (PRD section 2.1).
SIR_DEFAULTS = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,   # None -> derived as N - I0 - R0
    "I0": 1,
    "R0": 0,      # initial recovered count
    "days": 100,
    "dt": 1.0,
}


class SIRModel(EpidemicModel):
    """SIR model with basic reproduction number R0 = beta / gamma.

    Raises ValueError for a negative transmission rate or a non-positive
    recovery rate (R0 would be undefined or infinite).
    """

    def __init__(self, config=None) -> None:
        cfg = merge_config(SIR_DEFAULTS, config)
        super().__init__("SIR", cfg["days"], cfg["N"], cfg["dt"])
        self.beta = validate_non_negative(cfg["beta"], "beta (transmission rate)")
        self.gamma = validate_positive(cfg["gamma"], "gamma (recovery rate)")
        self.I0 = validate_non_negative(cfg["I0"], "I0")
        self.initial_recovered = validate_non_negative(cfg["R0"], "R0 (initial recovered)")
        self.S0 = resolve_susceptible(
            cfg["S0"], self.N,
            {"I0": self.I0, "R0": self.initial_recovered})
        self.basic_reproduction_number = self.beta / self.gamma

    def _derivative(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SIR equations for state y = [S, I, R]."""
        s, i, _ = y
        infection = self.beta * s * i / self.N
        return np.array([-infection, infection - self.gamma * i, self.gamma * i])

    def run_simulation(self) -> dict:
        """Integrate the model and return daily S, I, R arrays (plus time)."""
        traj = integrate_ode(self._derivative,
                             [self.S0, self.I0, self.initial_recovered],
                             self.days, self.dt)
        return {"time": self.time_axis(), "S": traj[:, 0],
                "I": traj[:, 1], "R": traj[:, 2]}
