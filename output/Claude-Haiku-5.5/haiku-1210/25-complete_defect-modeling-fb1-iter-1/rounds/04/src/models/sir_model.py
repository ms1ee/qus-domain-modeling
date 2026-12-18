"""Susceptible-Infectious-Recovered (SIR) model."""

from __future__ import annotations

from typing import Dict

import numpy as np

from .base import (
    check_population_balance,
    merge_config,
    require_days,
    require_dt,
    require_non_negative,
    require_population,
    require_positive,
    rk4_integrate,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


class SIRModel:
    """SIR model with dS/dt = -beta*S*I/N, dI/dt = beta*S*I/N - gamma*I,
    dR/dt = gamma*I.

    The config key ``R0`` is the initial number of recovered individuals; the
    basic reproduction number is available as ``basic_reproduction_number``.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_population("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.S0 = require_non_negative("S0", cfg["S0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.initial_recovered = require_non_negative("R0", cfg["R0"])
        check_population_balance(
            self.S0 + self.I0 + self.initial_recovered, self.N, "SIR initial state"
        )
        self.days = require_days(cfg["days"])
        self.dt = require_dt(cfg["dt"])
        self.basic_reproduction_number = self.beta / self.gamma

    def _derivatives(self, y: np.ndarray) -> np.ndarray:
        susceptible, infectious, _ = y
        new_infections = self.beta * susceptible * infectious / self.N
        recoveries = self.gamma * infectious
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Run the simulation and return daily arrays for S, I and R."""
        trajectory = rk4_integrate(
            self._derivatives,
            [self.S0, self.I0, self.initial_recovered],
            self.days,
            self.dt,
        )
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": trajectory[:, 0].copy(),
            "I": trajectory[:, 1].copy(),
            "R": trajectory[:, 2].copy(),
        }
