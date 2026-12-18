"""Susceptible-Infectious (SI) model.

Per-day equations with contact rate r, transmission rate beta, population N::

    dS/dt = -r * beta * S * I / N
    dI/dt =  r * beta * S * I / N
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from .numerics import integrate_daily
from .validation import (check_compartments, check_population, check_rate,
                         check_time, merge_config, raise_on_errors)

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """SI epidemic model integrated on a daily grid."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        """Create the model.

        Args:
            config: Optional overrides of DEFAULT_CONFIG (keys N, beta, r,
                S0, I0, days, dt).

        Raises:
            ValueError: If any parameter is invalid.
        """
        cfg = merge_config(DEFAULT_CONFIG, config)
        raise_on_errors(
            check_population(cfg["N"])
            + check_rate("beta", cfg["beta"])
            + check_rate("r", cfg["r"])
            + check_time(cfg["days"], cfg["dt"])
            + check_compartments(cfg["N"], {"S0": cfg["S0"], "I0": cfg["I0"]})
        )
        self.config = cfg
        self.N = int(cfg["N"])
        self.beta = float(cfg["beta"])
        self.r = float(cfg["r"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI equations."""
        S, I = y
        infection = self.r * self.beta * S * I / self.N
        return np.array([-infection, infection])

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Integrate the model.

        Returns:
            Dict with keys "S" and "I": arrays with one value per day
            from day 0 to day ``days``.
        """
        traj = integrate_daily(self._rhs, [self.S0, self.I0], self.days, self.dt)
        return {"S": traj[:, 0], "I": traj[:, 1]}
