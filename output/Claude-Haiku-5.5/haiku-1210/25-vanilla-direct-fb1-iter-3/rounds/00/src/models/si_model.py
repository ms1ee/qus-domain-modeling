"""Susceptible-Infectious (SI) model with contact-based transmission.

    dS/dt = -beta * r * S * I / N
    dI/dt = +beta * r * S * I / N
"""

from __future__ import annotations

import logging

import numpy as np

import config as project_config
import validation
from models._integrator import integrate_rk4

logger = logging.getLogger(__name__)


class SIModel:
    """SI model simulated with a fourth-order Runge-Kutta integrator."""

    def __init__(self, config=None):
        params = project_config.resolve_config("si", config, derive_s0_from=("I0",))
        validation.validate_si_config(params)
        self.config = params
        self.N = params["N"]
        self.beta = float(params["beta"])
        self.r = float(params["r"])
        self.S0 = float(params["S0"])
        self.I0 = float(params["I0"])
        self.days = int(params["days"])
        self.dt = float(params["dt"])

    def _derivatives(self, y: np.ndarray) -> np.ndarray:
        S, I = y
        flow = self.beta * self.r * S * I / self.N
        return np.array([-flow, flow])

    def run_simulation(self) -> dict:
        """Run the simulation; returns arrays of length days + 1."""
        y = integrate_rk4(self._derivatives, [self.S0, self.I0], self.days, self.dt)
        result = {
            "time": np.arange(self.days + 1),
            "S": y[:, 0].copy(),
            "I": y[:, 1].copy(),
        }
        for issue in validation.check_result_consistency({"S": result["S"], "I": result["I"]}, self.N):
            logger.warning("SI result consistency: %s", issue)
        return result
