"""Susceptible-Infectious-Recovered (SIR) model.

Equations:
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
Basic reproduction number: R0 = beta / gamma.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

import numpy as np

from models.numerics import rk4_integrate
from validation import (
    check_compartments,
    require_non_negative,
    require_positive,
    require_positive_int,
)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


class SIRModel:
    """SIR epidemic model.

    The config key ``R0`` is the initial number of recovered individuals; the
    basic reproduction number is available as ``basic_reproduction_number``.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.N = require_positive_int("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R0 = require_non_negative("R0", cfg["R0"])
        s0 = cfg["S0"] if cfg["S0"] is not None else self.N - self.I0 - self.R0
        self.S0 = require_non_negative("S0", s0)
        check_compartments(self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0})
        self.days = require_positive_int("days", cfg["days"])
        self.dt = require_positive("dt", cfg["dt"])
        self.basic_reproduction_number = self._compute_basic_reproduction_number()
        if self.gamma == 0:
            logger.warning("Recovery rate is zero: recovered compartment never grows")

    def _compute_basic_reproduction_number(self) -> float:
        """Return beta / gamma; infinity when gamma is zero and beta is positive."""
        if self.gamma > 0:
            return self.beta / self.gamma
        return float("inf") if self.beta > 0 else 0.0

    def _deriv(self, t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SIR equations."""
        s, i, _ = y
        new_infections = self.beta * s * i / self.N
        recoveries = self.gamma * i
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Integrate the model and return daily S, I and R arrays."""
        trajectory = rk4_integrate(
            self._deriv, [self.S0, self.I0, self.R0], self.days, self.dt
        )
        return {
            "S": trajectory[:, 0],
            "I": trajectory[:, 1],
            "R": trajectory[:, 2],
        }
