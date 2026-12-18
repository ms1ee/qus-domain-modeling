"""SI (Susceptible-Infectious) epidemic model."""
from __future__ import annotations

import numpy as np

from .common import (check_compartments, check_days, check_dt, check_number,
                     integrate_fixed_step, merge_config)

DEFAULT_CONFIG = {
    "N": 10000, "beta": 0.01, "r": 10.0, "S0": None, "I0": 1,
    "days": 200, "dt": 0.1,
}


class SIModel:
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_number("N", cfg["N"], minimum=0.0, strict=True)
        self.beta = check_number("beta", cfg["beta"])
        self.r = check_number("r", cfg["r"])
        self.I0 = check_number("I0", cfg["I0"])
        if cfg["S0"] is None:
            cfg["S0"] = self.N - self.I0
        self.S0 = check_number("S0", cfg["S0"])
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        check_compartments(self.N, {"S0": self.S0, "I0": self.I0})

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI equations."""
        S, I = y
        new_infections = self.beta * self.r * S * I / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> dict:
        """Run the simulation; returns arrays S, I (one value per day, day 0..days)."""
        traj = integrate_fixed_step(self._rhs, [self.S0, self.I0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
        }
