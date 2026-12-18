"""Susceptible-Infectious-Recovered (SIR) model.

Equations:
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
"""
from __future__ import annotations

import numpy as np

from models.base import basic_reproduction_number, integrate_rk4
from models.validation import ParameterValidator, ValidationError, raise_if_invalid

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,        # initial number of recovered individuals
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """Simulator for the SIR model with parameter validation and edge-case handling."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        errors = ParameterValidator().validate(
            cfg, rate_keys=("beta", "gamma"), compartment_keys=("S0", "I0", "R0"))
        if cfg.get("gamma") == 0 and not errors:
            errors.append(ValidationError(
                "GAMMA_ZERO",
                "gamma must be positive: with gamma=0 the basic reproduction number "
                "R0 = beta/gamma is undefined (division by zero)"))
        raise_if_invalid(errors)

        self.config = cfg
        self.name = "SIR"
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.R0 = float(cfg["R0"])          # initial recovered count
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.simulation_days = self.days
        self.basic_reproduction_number = basic_reproduction_number(self.beta, self.gamma)

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        S, I, _ = y
        new_infections = self.beta * S * I / self.N
        return np.array([-new_infections,
                         new_infections - self.gamma * I,
                         self.gamma * I])

    def run_simulation(self) -> dict:
        """Integrate; returns arrays 'S', 'I', 'R' and 'time' (day 0..days)."""
        traj = integrate_rk4(self._rhs, [self.S0, self.I0, self.R0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": traj[:, 0],
            "I": traj[:, 1],
            "R": traj[:, 2],
        }
