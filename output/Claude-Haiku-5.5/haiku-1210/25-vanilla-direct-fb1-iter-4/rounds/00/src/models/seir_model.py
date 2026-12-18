"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations (effective contact rate r):
    lambda = beta * r * (I + latent_infectiousness * E) / N
    dS/dt = -lambda * S
    dE/dt =  lambda * S - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

``latent_infectiousness`` is 0 for the standard model (exposed individuals
are not infectious). A positive value makes exposed individuals infectious
with that relative weight during the incubation period.

Basic reproduction number (next-generation method):
    R0 = beta * r * (1 / gamma + latent_infectiousness / sigma)
"""

from __future__ import annotations

import numpy as np

from .ode_utils import (integrate_daily, validate_compartments,
                        validate_number, validate_time_params)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": None,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """Deterministic SEIR model integrated with RK4."""

    def __init__(self, config=None):
        cfg = {**DEFAULT_CONFIG, **(config or {})}
        self.N = validate_number("N", cfg["N"], 0, strict=True)
        self.beta = validate_number("beta", cfg["beta"], 0)
        self.sigma = validate_number("sigma", cfg["sigma"], 0, strict=True)
        self.gamma = validate_number("gamma", cfg["gamma"], 0, strict=True)
        self.r = validate_number("r", cfg["r"], 0)
        self.latent_infectiousness = validate_number(
            "latent_infectiousness", cfg["latent_infectiousness"], 0)
        self.E0 = validate_number("E0", cfg["E0"], 0)
        self.I0 = validate_number("I0", cfg["I0"], 0)
        self.R0 = validate_number("R0", cfg["R0"], 0)
        if cfg["S0"] is None:
            self.S0 = self.N - self.E0 - self.I0 - self.R0
        else:
            self.S0 = validate_number("S0", cfg["S0"], 0)
        validate_compartments(self.N, {"S0": self.S0, "E0": self.E0,
                                       "I0": self.I0, "R0": self.R0})
        self.days, self.dt = validate_time_params(cfg["days"], cfg["dt"])
        self.R0_basic = self.beta * self.r * (
            1.0 / self.gamma + self.latent_infectiousness / self.sigma)

    def derivative(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SEIR equations for y = [S, E, I, R]."""
        S, E, I, _ = y
        lam = self.beta * self.r * (I + self.latent_infectiousness * E) / self.N
        new_exposed = lam * S
        return np.array([-new_exposed,
                         new_exposed - self.sigma * E,
                         self.sigma * E - self.gamma * I,
                         self.gamma * I])

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns arrays "S", "E", "I", "R", "time" for days 0..days and the
        float "R0_basic".
        """
        traj = integrate_daily(self.derivative,
                               [self.S0, self.E0, self.I0, self.R0],
                               self.days, self.dt)
        return {
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.R0_basic),
        }
