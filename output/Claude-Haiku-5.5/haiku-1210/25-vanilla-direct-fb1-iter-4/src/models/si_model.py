"""Susceptible-Infectious (SI) model.

Equations (with effective transmission rate beta * r):
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

from __future__ import annotations

import numpy as np

from .ode_utils import (integrate_daily, validate_compartments,
                        validate_number, validate_time_params)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """Deterministic SI model integrated with RK4."""

    def __init__(self, config=None):
        cfg = {**DEFAULT_CONFIG, **(config or {})}
        self.N = validate_number("N", cfg["N"], 0, strict=True)
        self.beta = validate_number("beta", cfg["beta"], 0)
        self.r = validate_number("r", cfg["r"], 0)
        self.S0 = validate_number("S0", cfg["S0"], 0)
        self.I0 = validate_number("I0", cfg["I0"], 0)
        validate_compartments(self.N, {"S0": self.S0, "I0": self.I0})
        self.days, self.dt = validate_time_params(cfg["days"], cfg["dt"])

    def derivative(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI equations for state y = [S, I]."""
        S, I = y
        new_infections = self.beta * self.r * S * I / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> dict:
        """Run the simulation; returns arrays "S" and "I" for days 0..days."""
        traj = integrate_daily(self.derivative, [self.S0, self.I0],
                               self.days, self.dt)
        return {"S": traj[:, 0], "I": traj[:, 1]}
