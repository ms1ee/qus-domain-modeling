"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations (force of infection lambda = beta * r * S * (I + eps * E) / N):
    dS/dt = -lambda
    dE/dt =  lambda - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

``eps`` (config key ``exposed_infectiousness``) is 0 for the standard model
and 1 when exposed individuals are also infectious (used for the latent-period
comparison). The basic reproduction number is
R0 = beta * r * (1 / gamma + eps / sigma).
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from models.numerics import rk4_integrate
from validation import (
    check_compartments,
    require_non_negative,
    require_positive,
    require_positive_int,
    require_probability,
)

DAYS_PER_MONTH = 30

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "S0": None,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "months": 6,
    "days": None,
    "dt": 1.0,
    "exposed_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR epidemic model integrated with RK4.

    With ``config=None`` the PRD parameters are used: N=10000, S0=N-1, E0=0,
    I0=1, R0=0. The simulation length is ``months * 30`` days unless ``days``
    is given explicitly.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.N = require_positive_int("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.sigma = require_non_negative("sigma", cfg["sigma"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.r = require_non_negative("r", cfg["r"])
        self.E0 = require_non_negative("E0", cfg["E0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R0 = require_non_negative("R0", cfg["R0"])
        s0 = cfg["S0"] if cfg["S0"] is not None else self.N - self.E0 - self.I0 - self.R0
        self.S0 = require_non_negative("S0", s0)
        check_compartments(
            self.N, {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0}
        )
        self.simulation_months = require_positive_int("months", cfg["months"])
        if cfg["days"] is None:
            self.days = self.simulation_months * DAYS_PER_MONTH
        else:
            self.days = require_positive_int("days", cfg["days"])
        self.dt = require_positive("dt", cfg["dt"])
        self.exposed_infectiousness = require_probability(
            "exposed_infectiousness", cfg["exposed_infectiousness"]
        )
        self.basic_reproduction_number = self._compute_r0()

    def _compute_r0(self) -> float:
        """Return the basic reproduction number for the configured parameters."""
        if self.gamma <= 0:
            return float("inf") if self.beta > 0 else 0.0
        factor = 1.0 / self.gamma
        if self.exposed_infectiousness > 0:
            if self.sigma <= 0:
                return float("inf")
            factor += self.exposed_infectiousness / self.sigma
        return self.beta * self.r * factor

    def _deriv(self, t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SEIR equations."""
        s, e, i, _ = y
        force = self.beta * self.r * s * (i + self.exposed_infectiousness * e) / self.N
        progression = self.sigma * e
        recovery = self.gamma * i
        return np.array([-force, force - progression, progression - recovery, recovery])

    def run_simulation(self) -> Dict[str, Any]:
        """Integrate the model and return daily S, E, I, R, time and R0_basic."""
        trajectory = rk4_integrate(
            self._deriv, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt
        )
        return {
            "S": trajectory[:, 0],
            "E": trajectory[:, 1],
            "I": trajectory[:, 2],
            "R": trajectory[:, 3],
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": self.basic_reproduction_number,
        }
