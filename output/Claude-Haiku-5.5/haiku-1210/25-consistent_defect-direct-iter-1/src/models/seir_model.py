"""SEIR (Susceptible-Exposed-Infectious-Recovered) epidemic model.

Equations (contact rate r, transmission rate beta, incubation-to-infection rate sigma,
recovery rate gamma):
    dS/dt = -beta * r * S * I / N
    dE/dt =  beta * r * S * I / N - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

Basic reproduction number: R0 = beta * r / gamma.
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
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
}
OTHER_COMPARTMENTS = ("E0", "I0", "R0")


class SEIRModel:
    """SEIR model with the PRD defaults (S0 = N - 1, E0 = 0, I0 = 1, R0 = 0)."""

    def __init__(self, config=None):
        self.config = self.validate_config(config)
        cfg = self.config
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
        if self.gamma == 0:
            logger.warning("gamma=0: no recovery occurs and the basic reproduction number is infinite")
        self.basic_reproduction_number = self.calculate_r0()

    def calculate_r0(self) -> float:
        """Return R0 = beta * r / gamma, or infinity when gamma is zero."""
        if self.gamma == 0:
            return float("inf")
        return self.beta * self.r / self.gamma

    @staticmethod
    def validate_config(config) -> dict:
        """Validate a configuration and return the merged parameter dictionary."""
        cfg = merge_config(DEFAULT_CONFIG, config, OTHER_COMPARTMENTS)
        errors: list = []
        check_population(cfg["N"], errors)
        check_non_negative(
            {"beta": cfg["beta"], "sigma": cfg["sigma"], "gamma": cfg["gamma"], "r": cfg["r"]},
            errors,
        )
        check_time_parameters(cfg["days"], cfg["dt"], errors)
        check_initial_conditions(
            cfg["N"],
            {"S0": cfg["S0"], "E0": cfg["E0"], "I0": cfg["I0"], "R0": cfg["R0"]},
            errors,
        )
        raise_if_errors(errors)
        return cfg

    def run_simulation(self) -> dict:
        """Integrate the SEIR system.

        Returns a dict with daily arrays "S", "E", "I", "R", "time" and the float
        "R0_basic".
        """
        self.validate_config(self.config)
        N = float(self.N)
        beta_eff = self.beta * self.r
        sigma = self.sigma
        gamma = self.gamma

        def deriv(y: np.ndarray) -> np.ndarray:
            S, E, I, _ = y
            new_exposed = beta_eff * S * I / N
            return np.array(
                [
                    -new_exposed,
                    new_exposed - sigma * E,
                    sigma * E - gamma * I,
                    gamma * I,
                ]
            )

        y0 = np.array([self.S0, self.E0, self.I0, self.R0], dtype=float)
        traj = rk4_integrate(deriv, y0, self.days, self.dt, project=clip_nonnegative)
        return {
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
