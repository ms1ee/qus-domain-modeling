"""Susceptible-Infectious-Recovered (SIR) model.

    dS/dt = -beta * S * I / N
    dI/dt = beta * S * I / N - gamma * I
    dR/dt = gamma * I
"""

from __future__ import annotations

import logging

import numpy as np

import config as project_config
import validation
from models._integrator import integrate_rk4

logger = logging.getLogger(__name__)


class SIRModel:
    """SIR model with parameter validation and edge-case handling."""

    def __init__(self, config=None):
        params = project_config.resolve_config("sir", config, derive_s0_from=("I0", "R0"))
        validation.validate_sir_config(params)
        self.config = params
        self.N = params["N"]
        self.beta = float(params["beta"])
        self.gamma = float(params["gamma"])
        self.S0 = float(params["S0"])
        self.I0 = float(params["I0"])
        self.R0 = float(params["R0"])  # initial number of recovered individuals
        self.days = int(params["days"])
        self.dt = float(params["dt"])

    def basic_reproduction_number(self) -> float:
        """Basic reproduction number R0 = beta / gamma (gamma is validated > 0)."""
        return self.beta / self.gamma

    def _derivatives(self, y: np.ndarray) -> np.ndarray:
        S, I, _ = y
        new_infections = self.beta * S * I / self.N
        recoveries = self.gamma * I
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self) -> dict:
        """Run the simulation; returns "time", "S", "I", "R" arrays of length days + 1."""
        y = integrate_rk4(self._derivatives, [self.S0, self.I0, self.R0], self.days, self.dt)
        result = {
            "time": np.arange(self.days + 1),
            "S": y[:, 0].copy(),
            "I": y[:, 1].copy(),
            "R": y[:, 2].copy(),
        }
        issues = validation.check_result_consistency(
            {"S": result["S"], "I": result["I"], "R": result["R"]}, self.N)
        for issue in issues:
            logger.warning("SIR result consistency: %s", issue)
        return result
