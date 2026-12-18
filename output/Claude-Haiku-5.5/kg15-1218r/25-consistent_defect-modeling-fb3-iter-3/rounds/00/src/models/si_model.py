"""Susceptible-Infectious (SI) model.

Equations (effective contact rate k = beta * r):
    dS/dt = -k * S * I / N
    dI/dt =  k * S * I / N
"""

from __future__ import annotations

import numpy as np

from models.base import EpidemicModel, merge_config, rk4_integrate
from validation import ParameterValidator, raise_on_errors

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


class SIModel(EpidemicModel):
    """SI model with transmission rate beta and contact rate r."""

    def __init__(self, config=None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        validator = ParameterValidator()
        errors = validator.validate_config(
            cfg,
            rate_bounds={"beta": None, "r": None},
            compartments=("S0", "I0"),
        )
        raise_on_errors("SI", errors)
        super().__init__("SI", int(cfg["N"]), int(cfg["days"]), float(cfg["dt"]))
        self.N = int(cfg["N"])
        self.beta = float(cfg["beta"])
        self.r = float(cfg["r"])
        self.initial_susceptible = float(cfg["S0"])
        self.initial_infectious = float(cfg["I0"])

    def run_simulation(self) -> dict:
        """Integrate the SI system; returns arrays S, I and time (one value per day)."""
        k = self.beta * self.r
        N = float(self.N)

        def rhs(y: np.ndarray) -> np.ndarray:
            s, i = y
            lam = k * s * i / N
            return np.array([-lam, lam])

        traj = rk4_integrate(
            rhs,
            [self.initial_susceptible, self.initial_infectious],
            self.simulation_days,
            self.time_step,
        )
        return {
            "time": self.time_axis(),
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
        }
