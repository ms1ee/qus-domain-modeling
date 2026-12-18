"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations (force of infection uses contact rate r):
    lambda = beta * r * (I + w * E) / N      (w = 1 if latent period is infectious)
    dS/dt = -lambda * S
    dE/dt =  lambda * S - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I
"""
from __future__ import annotations

import numpy as np

from models.base import basic_reproduction_number, integrate_rk4
from models.validation import ParameterValidator, raise_if_invalid

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": None,           # None -> N - E0 - I0 - R0
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "latent_infectious": False,
}


class SEIRModel:
    """Simulator for the SEIR model."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        if cfg["S0"] is None:
            cfg["S0"] = cfg["N"] - cfg["E0"] - cfg["I0"] - cfg["R0"]
        errors = ParameterValidator().validate(
            cfg, rate_keys=("beta", "sigma", "gamma", "r"),
            compartment_keys=("S0", "E0", "I0", "R0"))
        raise_if_invalid(errors)

        self.config = cfg
        self.name = "SEIR"
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.r = float(cfg["r"])
        self.S0 = float(cfg["S0"])
        self.E0 = float(cfg["E0"])
        self.I0 = float(cfg["I0"])
        self.R0 = float(cfg["R0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.latent_infectious = bool(cfg["latent_infectious"])
        self.latent_weight = 1.0 if self.latent_infectious else 0.0
        self.simulation_days = self.days
        self.R0_basic = basic_reproduction_number(self.beta * self.r, self.gamma)

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        S, E, I, _ = y
        force = self.beta * self.r * (I + self.latent_weight * E) / self.N
        new_exposed = force * S
        return np.array([
            -new_exposed,
            new_exposed - self.sigma * E,
            self.sigma * E - self.gamma * I,
            self.gamma * I,
        ])

    def run_simulation(self) -> dict:
        """Integrate; returns 'S', 'E', 'I', 'R', 'time' arrays and 'R0_basic'."""
        traj = integrate_rk4(self._rhs, [self.S0, self.E0, self.I0, self.R0],
                             self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "R0_basic": float(self.R0_basic),
        }
