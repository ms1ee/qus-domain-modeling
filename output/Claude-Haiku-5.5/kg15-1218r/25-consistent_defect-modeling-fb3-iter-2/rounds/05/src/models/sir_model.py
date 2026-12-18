"""Susceptible-Infectious-Recovered (SIR) epidemic model."""

from __future__ import annotations

import logging
import time

import numpy as np

from models.common import integrate_rk4
from models.validation import ParameterValidator

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,  # initial number of recovered individuals
    "days": 100,
    "dt": 1.0,
}


class SIRModel:
    """SIR model with frequency-dependent transmission.

    dS/dt = -beta*S*I/N, dI/dt = beta*S*I/N - gamma*I, dR/dt = gamma*I.
    The basic reproduction number follows the PRD definition R0 = beta/gamma.
    """

    model_name = "SIR"

    def __init__(self, config=None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        validator = ParameterValidator()
        validator.validate_sir(cfg)
        validator.raise_if_invalid("SIR model: ")
        self.config = cfg
        self.N = int(cfg["N"])
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = int(cfg["S0"])
        self.I0 = int(cfg["I0"])
        self.initial_recovered = int(cfg["R0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.runtime_seconds = 0.0
        if self.gamma == 0.0:
            logger.warning(
                "gamma = 0: recovery is disabled, the SIR model reduces to the SI model; "
                "R0 = beta/gamma is undefined and reported as infinity"
            )

    @property
    def basic_reproduction_number(self) -> float:
        """R0 = beta / gamma; returns infinity when gamma = 0 instead of dividing by zero."""
        if self.gamma == 0.0:
            return float("inf")
        return self.beta / self.gamma

    def _derivatives(self, y: np.ndarray) -> np.ndarray:
        s, i, _ = y
        new_infections = self.beta * s * i / self.N
        return np.array([-new_infections, new_infections - self.gamma * i, self.gamma * i])

    def run_simulation(self) -> dict:
        """Run the simulation; returns arrays "S", "I", "R" with one value per day."""
        start = time.perf_counter()
        y0 = [self.S0, self.I0, self.initial_recovered]
        traj = integrate_rk4(self._derivatives, y0, self.days, self.dt)
        self.runtime_seconds = time.perf_counter() - start
        return {
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
            "R": traj[:, 2].copy(),
        }
