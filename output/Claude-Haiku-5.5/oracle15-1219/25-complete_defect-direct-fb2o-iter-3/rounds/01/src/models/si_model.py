"""Susceptible-Infectious (SI) model with contact rate."""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

import numpy as np

from models.common import (check_number, check_population_split,
                           check_time_settings, integrate, merge_config)

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N."""

    def __init__(self, config: Optional[Mapping[str, Any]] = None) -> None:
        """Create the model and validate its parameters.

        Raises:
            ValueError: if any parameter is invalid or S0 + I0 != N.
        """
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_number("N", cfg["N"], minimum=0, strict=True)
        self.beta = check_number("beta", cfg["beta"], minimum=0)
        self.r = check_number("r", cfg["r"], minimum=0)
        self.S0 = check_number("S0", cfg["S0"], minimum=0)
        self.I0 = check_number("I0", cfg["I0"], minimum=0)
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])
        check_population_split(self.N, {"S0": self.S0, "I0": self.I0})
        self.S: Optional[np.ndarray] = None
        self.I: Optional[np.ndarray] = None

    def _derivative(self, t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI equations."""
        s, i = y
        infection = self.beta * self.r * s * i / self.N
        return np.array([-infection, infection])

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Integrate the model and return daily S and I values (day 0..days)."""
        traj = integrate(self._derivative, [self.S0, self.I0], self.days, self.dt)
        self.S = traj[:, 0].copy()
        self.I = traj[:, 1].copy()
        return {"S": self.S.copy(), "I": self.I.copy()}
