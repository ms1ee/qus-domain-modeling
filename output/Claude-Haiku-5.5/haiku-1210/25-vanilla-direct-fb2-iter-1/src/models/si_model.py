"""SI (Susceptible-Infectious) model.

Force of infection: new infections per day = beta * r * S * I / N.
"""

from __future__ import annotations

from typing import Dict, Optional

import numpy as np

from .common import (
    require_non_negative,
    require_population_balance,
    require_positive,
    require_time_settings,
    rk4_integrate,
)

DEFAULT_CONFIG: Dict[str, object] = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


class SIModel:
    """Deterministic SI model integrated with RK4."""

    def __init__(self, config: Optional[Dict[str, object]] = None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.r = require_non_negative("r", cfg["r"])
        self.S0 = require_non_negative("S0", cfg["S0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        require_population_balance({"S0": self.S0, "I0": self.I0}, self.N)
        self.days, self.dt = require_time_settings(cfg["days"], cfg["dt"])
        self.config = cfg

    def _rhs(self, _t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI equations."""
        susceptible, infected = y
        new_infections = self.beta * self.r * susceptible * infected / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Run the simulation and return daily S and I values (day 0 to days)."""
        trajectory = rk4_integrate(self._rhs, [self.S0, self.I0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": trajectory[:, 0],
            "I": trajectory[:, 1],
        }
