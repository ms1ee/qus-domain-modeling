"""SI (Susceptible-Infectious) model (PRD Section 2.1).

Dynamics:
    dS/dt = -beta * r * S * I / N
    dI/dt = +beta * r * S * I / N
"""

from __future__ import annotations

from typing import Dict, Optional

import numpy as np

from models._common import (
    check_int,
    check_number,
    check_population_split,
    check_time_settings,
    integrate_ode,
    merge_config,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


class SIModel:
    """Susceptible-Infectious model with contact rate r."""

    def __init__(self, config: Optional[dict] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_int("N", cfg["N"], 1)
        self.beta = check_number("beta", cfg["beta"], non_negative=True)
        self.r = check_number("r", cfg["r"], non_negative=True)
        self.S0 = check_int("S0", cfg["S0"], 0)
        self.I0 = check_int("I0", cfg["I0"], 0)
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])
        check_population_split(self.N, {"S0": self.S0, "I0": self.I0})
        self.result: Optional[Dict[str, np.ndarray]] = None

    def _rhs(self, t: float, y) -> list:
        """Right-hand side of the SI equations."""
        susceptible, infectious = y
        new_infections = self.beta * self.r * susceptible * infectious / self.N
        return [-new_infections, new_infections]

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Run the simulation.

        Returns:
            dict with "S" and "I" arrays, one value per day from day 0 to days.
        """
        state = integrate_ode(self._rhs, [self.S0, self.I0], self.days, self.dt)
        self.result = {"S": state[:, 0].copy(), "I": state[:, 1].copy()}
        return self.result
