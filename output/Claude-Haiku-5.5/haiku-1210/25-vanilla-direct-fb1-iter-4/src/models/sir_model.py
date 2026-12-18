"""Susceptible-Infectious-Recovered (SIR) model with parameter validation.

Equations:
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
Basic reproduction number: R0 = beta / gamma.
"""

from __future__ import annotations

import numpy as np

from .ode_utils import (integrate_daily, validate_compartments,
                        validate_number, validate_time_params)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


class SIRModel:
    """SIR model with strict validation of every configuration value.

    The configuration key ``R0`` is the *initial number of recovered
    individuals*; the basic reproduction number is exposed as
    ``basic_reproduction_number``.
    """

    def __init__(self, config=None):
        cfg = {**DEFAULT_CONFIG, **(config or {})}
        # Population value checks
        self.N = validate_number("N", cfg["N"], 0, strict=True)
        # Rate checks: negative beta is rejected, gamma=0 is rejected explicitly
        self.beta = validate_number("beta", cfg["beta"], 0)
        gamma_value = validate_number("gamma", cfg["gamma"], 0)
        if gamma_value == 0:
            raise ValueError(
                "gamma must be > 0: a zero recovery rate makes R0 = beta/gamma undefined")
        self.gamma = gamma_value
        # Initial condition checks
        self.S0 = validate_number("S0", cfg["S0"], 0)
        self.I0 = validate_number("I0", cfg["I0"], 0)
        self.R0 = validate_number("R0", cfg["R0"], 0)
        validate_compartments(self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0})
        # Time parameter checks
        self.days, self.dt = validate_time_params(cfg["days"], cfg["dt"])
        self.basic_reproduction_number = self.beta / self.gamma

    def derivative(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SIR equations for y = [S, I, R]."""
        S, I, _ = y
        infection = self.beta * S * I / self.N
        recovery = self.gamma * I
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self) -> dict:
        """Run the simulation; returns arrays "S", "I", "R" for days 0..days."""
        traj = integrate_daily(self.derivative, [self.S0, self.I0, self.R0],
                               self.days, self.dt)
        return {"S": traj[:, 0], "I": traj[:, 1], "R": traj[:, 2]}
