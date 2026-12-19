"""Susceptible-Infectious (SI) model with mass-action contact transmission."""
from __future__ import annotations

import numpy as np

from models.base_model import (
    EpidemicModel,
    integrate_ode,
    merge_config,
    resolve_susceptible,
    validate_non_negative,
)

# Default parameters of the SI model (PRD section 2.1).
SI_DEFAULTS = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": None,  # None -> derived as N - I0
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel(EpidemicModel):
    """SI model: dS/dt = -r*beta*S*I/N and dI/dt = +r*beta*S*I/N."""

    def __init__(self, config=None) -> None:
        cfg = merge_config(SI_DEFAULTS, config)
        super().__init__("SI", cfg["days"], cfg["N"], cfg["dt"])
        self.beta = validate_non_negative(cfg["beta"], "beta")
        self.r = validate_non_negative(cfg["r"], "r")
        self.I0 = validate_non_negative(cfg["I0"], "I0")
        self.S0 = resolve_susceptible(cfg["S0"], self.N, {"I0": self.I0})

    def _derivative(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI equations for state y = [S, I]."""
        s, i = y
        new_infections = self.r * self.beta * s * i / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> dict:
        """Integrate the model and return daily S and I arrays (plus time)."""
        traj = integrate_ode(self._derivative, [self.S0, self.I0],
                             self.days, self.dt)
        return {"time": self.time_axis(), "S": traj[:, 0], "I": traj[:, 1]}
