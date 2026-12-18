"""Susceptible-Infectious-Recovered (SIR) model with validation and edge-case handling.

Equations:
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
Basic reproduction number: R0 = beta / gamma.

Edge cases:
    gamma = 0 makes R0 = beta / gamma undefined (division by zero); it is
    rejected with a ValueError that explains the problem.
    Negative or out-of-range rates, abnormal initial conditions, and incorrect
    time parameters are rejected with ValueError messages.
"""

from __future__ import annotations

import logging
import math

import numpy as np

from models.base import EpidemicModel, default_susceptible, merge_config, rk4_integrate
from validation import ParameterValidator, raise_on_errors

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,  # None -> N - I0 - R0
    "I0": 1,
    "R0": 0,  # initial recovered count
    "days": 100,
    "dt": 0.1,
}


class SIRModel(EpidemicModel):
    """SIR model; parameters are validated on construction."""

    def __init__(self, config=None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        if cfg["S0"] is None:
            cfg["S0"] = default_susceptible(cfg["N"], cfg["I0"], cfg["R0"])
        validator = ParameterValidator()
        errors = validator.validate_sir(cfg)
        if not errors and cfg["gamma"] == 0:
            # R0 = beta / gamma is undefined for gamma = 0; reject with a clear message
            errors.append(
                "gamma must be positive: gamma=0 makes the basic reproduction number "
                "R0 = beta/gamma undefined (division by zero)"
            )
            validator.add_error("out_of_range", errors[-1])
        raise_on_errors("SIR", errors)

        super().__init__("SIR", int(cfg["N"]), int(cfg["days"]), float(cfg["dt"]))
        self.N = int(cfg["N"])
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.initial_susceptible = float(cfg["S0"])
        self.initial_infectious = float(cfg["I0"])
        self.initial_recovered = float(cfg["R0"])
        self.warnings = list(validator.warnings)
        # gamma > 0 is guaranteed here; guard kept for safety
        self.basic_reproduction_number = self.beta / self.gamma if self.gamma > 0 else math.inf

    def run_simulation(self) -> dict:
        """Integrate the SIR system; returns arrays S, I, R and time (one value per day)."""
        N = float(self.N)
        beta = self.beta
        gamma = self.gamma

        def rhs(y: np.ndarray) -> np.ndarray:
            s, i, _ = y
            infection = beta * s * i / N
            return np.array([-infection, infection - gamma * i, gamma * i])

        traj = rk4_integrate(
            rhs,
            [self.initial_susceptible, self.initial_infectious, self.initial_recovered],
            self.simulation_days,
            self.time_step,
        )
        return {
            "time": self.time_axis(),
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
            "R": traj[:, 2].copy(),
        }
