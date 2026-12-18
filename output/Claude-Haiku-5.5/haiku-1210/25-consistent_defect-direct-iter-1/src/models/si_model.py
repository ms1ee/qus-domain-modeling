"""SI (Susceptible-Infectious) epidemic model.

Equations (contact rate r, transmission rate beta):
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""
from __future__ import annotations

import logging

import numpy as np

from models._common import (
    check_initial_conditions,
    check_non_negative,
    check_population,
    check_time_parameters,
    clip_nonnegative,
    merge_config,
    raise_if_errors,
    rk4_integrate,
)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}
OTHER_COMPARTMENTS = ("I0",)


class SIModel:
    """SI model with a daily output resolution."""

    def __init__(self, config=None):
        self.config = self.validate_config(config)
        cfg = self.config
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.r = float(cfg["r"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])

    @staticmethod
    def validate_config(config) -> dict:
        """Validate a configuration and return the merged parameter dictionary."""
        cfg = merge_config(DEFAULT_CONFIG, config, OTHER_COMPARTMENTS)
        errors: list = []
        check_population(cfg["N"], errors)
        check_non_negative({"beta": cfg["beta"], "r": cfg["r"]}, errors)
        check_time_parameters(cfg["days"], cfg["dt"], errors)
        check_initial_conditions(cfg["N"], {"S0": cfg["S0"], "I0": cfg["I0"]}, errors)
        raise_if_errors(errors)
        return cfg

    def run_simulation(self) -> dict:
        """Integrate the SI system and return daily S and I arrays (days 0..days)."""
        self.validate_config(self.config)
        N = float(self.N)
        coefficient = self.beta * self.r

        def deriv(y: np.ndarray) -> np.ndarray:
            S, I = y
            new_infections = coefficient * S * I / N
            return np.array([-new_infections, new_infections])

        y0 = np.array([self.S0, self.I0], dtype=float)
        traj = rk4_integrate(deriv, y0, self.days, self.dt, project=clip_nonnegative)
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy()}
