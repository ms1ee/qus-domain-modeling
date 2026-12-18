"""SIR (Susceptible-Infectious-Recovered) model (PRD Section 2.1).

Dynamics:
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

The basic reproduction number is R0 = beta / gamma.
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
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """SIR model. The config key ``R0`` is the initial recovered count."""

    def __init__(self, config: Optional[dict] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_int("N", cfg["N"], 1)
        self.beta = check_number("beta", cfg["beta"], non_negative=True)
        self.gamma = check_number("gamma", cfg["gamma"], positive=True)
        self.S0 = check_int("S0", cfg["S0"], 0)
        self.I0 = check_int("I0", cfg["I0"], 0)
        self.initial_recovered = check_int("R0", cfg["R0"], 0)
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])
        check_population_split(
            self.N,
            {"S0": self.S0, "I0": self.I0, "R0": self.initial_recovered},
        )
        self.basic_reproduction_number = self.beta / self.gamma
        self.result: Optional[Dict[str, np.ndarray]] = None

    def _rhs(self, t: float, y) -> list:
        """Right-hand side of the SIR equations."""
        susceptible, infectious, _ = y
        new_infections = self.beta * susceptible * infectious / self.N
        return [
            -new_infections,
            new_infections - self.gamma * infectious,
            self.gamma * infectious,
        ]

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Run the simulation.

        Returns:
            dict with "S", "I" and "R" arrays (one value per day, day 0..days).

        Raises:
            RuntimeError: if the integrator fails.
        """
        initial = [self.S0, self.I0, self.initial_recovered]
        state = integrate_ode(self._rhs, initial, self.days, self.dt)
        self.result = {
            "S": state[:, 0].copy(),
            "I": state[:, 1].copy(),
            "R": state[:, 2].copy(),
        }
        return self.result
