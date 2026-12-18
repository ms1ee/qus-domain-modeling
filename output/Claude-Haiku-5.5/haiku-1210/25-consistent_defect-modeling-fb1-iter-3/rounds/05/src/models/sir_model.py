"""SIR (Susceptible-Infectious-Recovered) epidemic model with parameter validation."""

from __future__ import annotations

import logging
import math
from typing import Dict, List, Optional

import numpy as np

from models.base import integrate_rk4, merge_config, to_finite_float
from models.validation import sir_warnings, validate_sir_config

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999.0,
    "I0": 1.0,
    "R0": 0.0,
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """SIR model: dS = -beta*S*I/N, dI = beta*S*I/N - gamma*I, dR = gamma*I.

    ``R0`` in the configuration is the initial number of recovered individuals;
    the basic reproduction number is exposed via ``basic_reproduction_number``.
    """

    def __init__(self, config: Optional[dict] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        if config is not None and "S0" not in config:
            # Derive S0 from the other initial states when the caller did not give it.
            cfg["S0"] = (
                to_finite_float("N", cfg["N"])
                - to_finite_float("I0", cfg["I0"])
                - to_finite_float("R0", cfg["R0"])
            )
        errors = validate_sir_config(cfg)
        if errors:
            raise ValueError("Invalid SIR parameters: " + "; ".join(errors))
        self.N = float(cfg["N"])
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.R0 = float(cfg["R0"])
        self.days = int(float(cfg["days"]))
        self.dt = float(cfg["dt"])
        self.warnings: List[str] = sir_warnings(cfg)
        for message in self.warnings:
            logger.warning(message)

    @property
    def basic_reproduction_number(self) -> float:
        """R0 = beta / gamma, with safe handling of gamma = 0 (returns infinity)."""
        if self.gamma == 0:
            return math.inf if self.beta > 0 else 0.0
        return self.beta / self.gamma

    def _current_config(self) -> dict:
        """Snapshot of the current attributes, used to re-validate before running."""
        return {
            "N": self.N,
            "beta": self.beta,
            "gamma": self.gamma,
            "S0": self.S0,
            "I0": self.I0,
            "R0": self.R0,
            "days": self.days,
            "dt": self.dt,
        }

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Integrate the SIR model; return daily S, I, R arrays (day 0 .. days)."""
        errors = validate_sir_config(self._current_config())
        if errors:
            raise ValueError("Invalid SIR parameters: " + "; ".join(errors))

        beta, gamma, population = self.beta, self.gamma, self.N

        def derivatives(state: np.ndarray) -> np.ndarray:
            s_val, i_val, _ = state
            new_infections = beta * s_val * i_val / population
            return np.array(
                [-new_infections, new_infections - gamma * i_val, gamma * i_val]
            )

        trajectory = integrate_rk4(
            derivatives, [self.S0, self.I0, self.R0], self.days, self.dt
        )
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": trajectory[:, 0].copy(),
            "I": trajectory[:, 1].copy(),
            "R": trajectory[:, 2].copy(),
        }
