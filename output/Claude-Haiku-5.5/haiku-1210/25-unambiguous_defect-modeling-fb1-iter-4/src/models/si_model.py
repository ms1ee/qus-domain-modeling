"""Classic SI (Susceptible-Infectious) model.

The force of infection is beta * r * S * I / N, giving
    dS/dt = -beta * r * S * I / N
    dI/dt = +beta * r * S * I / N
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from models.common import (check_days, check_dt, check_non_negative,
                           check_positive, rk4_integrate)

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
    """SI epidemic model integrated with a fourth-order Runge-Kutta scheme."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = int(check_positive("N", cfg["N"]))
        self.beta = check_non_negative("beta", cfg["beta"])
        self.r = check_non_negative("r", cfg["r"])
        self.S0 = check_non_negative("S0", cfg["S0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        self._validate_population()

    def _validate_population(self) -> None:
        """Ensure the initial compartments fit inside the population."""
        if self.S0 + self.I0 > self.N:
            raise ValueError(
                f"S0 + I0 ({self.S0 + self.I0}) exceeds the population N ({self.N})"
            )

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Run the simulation.

        Returns a dictionary with arrays "S", "I" and "time" (one value per day,
        day 0 to day `days`).
        """
        self._validate_population()
        rate = self.beta * self.r / self.N

        def deriv(y: np.ndarray) -> np.ndarray:
            infection = rate * y[0] * y[1]
            return np.array([-infection, infection])

        history = rk4_integrate(deriv, [self.S0, self.I0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": history[:, 0],
            "I": history[:, 1],
        }
