"""Susceptible-Infectious-Recovered (SIR) epidemic model.

Equations:
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
"""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

import numpy as np

from models.base import (merge_config, require_dt, require_int, require_non_negative,
                         require_positive, rk4_integrate)

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """Deterministic SIR model integrated with RK4.

    The config key ``R0`` is the initial number of recovered individuals; the
    basic reproduction number beta/gamma is available via
    :meth:`basic_reproduction_number`.
    """

    def __init__(self, config: Optional[Mapping[str, Any]] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("transmission rate beta", cfg["beta"])
        gamma = require_non_negative("recovery rate gamma", cfg["gamma"])
        if gamma == 0:
            raise ValueError("recovery rate gamma must be positive "
                             "(a zero recovery rate gives an infinite R0)")
        self.gamma = gamma
        self.S0 = require_non_negative("S0", cfg["S0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R0 = require_non_negative("R0 (initial recovered)", cfg["R0"])
        if self.S0 + self.I0 + self.R0 > self.N + 1e-9:
            raise ValueError("S0 + I0 + R0 must not exceed N")
        self.days = require_int("days", cfg["days"], minimum=1)
        self.dt = require_dt(cfg["dt"])

    def basic_reproduction_number(self) -> float:
        """Return R0 = beta / gamma."""
        return self.beta / self.gamma

    def _rhs(self, t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SIR equations."""
        susceptible, infectious, _ = y
        new_infections = self.beta * susceptible * infectious / self.N
        recoveries = self.gamma * infectious
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Run the simulation; arrays hold one value per day from day 0 to ``days``."""
        traj = rk4_integrate(self._rhs, [self.S0, self.I0, self.R0], self.days, self.dt)
        return {"S": traj[:, 0], "I": traj[:, 1], "R": traj[:, 2]}
