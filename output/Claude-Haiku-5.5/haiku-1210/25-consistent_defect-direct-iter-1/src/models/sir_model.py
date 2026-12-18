"""SIR (Susceptible-Infectious-Recovered) epidemic model.

Equations:
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

Basic reproduction number: R0 = beta / gamma. With gamma = 0 the model has no
recovery (it reduces to the SI model) and R0 is reported as infinity.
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
    "beta": 0.05,
    "gamma": 0.1,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}
OTHER_COMPARTMENTS = ("I0", "R0")


class SIRModel:
    """SIR model. ``R0`` in the configuration is the initial recovered count."""

    def __init__(self, config=None):
        self.config = self.validate_config(config)
        cfg = self.config
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.initial_recovered = float(cfg["R0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        if self.gamma == 0:
            logger.warning(
                "gamma=0: no recovery occurs; the SIR model reduces to the SI model and R0 is infinite"
            )
        self.basic_reproduction_number = self.calculate_r0()

    def calculate_r0(self) -> float:
        """Return R0 = beta / gamma, or infinity when gamma is zero."""
        if self.gamma == 0:
            return float("inf")
        return self.beta / self.gamma

    @staticmethod
    def validate_config(config) -> dict:
        """Validate a configuration and return the merged parameter dictionary.

        Detects negative values, out-of-range parameters, abnormal initial
        conditions, incorrect time parameters and abnormal population values.
        All problems found are reported together in one ValueError.
        """
        cfg = merge_config(DEFAULT_CONFIG, config, OTHER_COMPARTMENTS)
        errors: list = []
        check_population(cfg["N"], errors)
        check_non_negative({"beta": cfg["beta"], "gamma": cfg["gamma"]}, errors)
        check_time_parameters(cfg["days"], cfg["dt"], errors)
        check_initial_conditions(
            cfg["N"],
            {"S0": cfg["S0"], "I0": cfg["I0"], "R0": cfg["R0"]},
            errors,
        )
        raise_if_errors(errors)
        return cfg

    def run_simulation(self) -> dict:
        """Integrate the SIR system and return daily S, I and R arrays."""
        self.validate_config(self.config)
        N = float(self.N)
        beta = self.beta
        gamma = self.gamma

        def deriv(y: np.ndarray) -> np.ndarray:
            S, I, _ = y
            new_infections = beta * S * I / N
            return np.array([-new_infections, new_infections - gamma * I, gamma * I])

        y0 = np.array([self.S0, self.I0, self.initial_recovered], dtype=float)
        traj = rk4_integrate(deriv, y0, self.days, self.dt, project=clip_nonnegative)
        return {
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
            "R": traj[:, 2].copy(),
        }
