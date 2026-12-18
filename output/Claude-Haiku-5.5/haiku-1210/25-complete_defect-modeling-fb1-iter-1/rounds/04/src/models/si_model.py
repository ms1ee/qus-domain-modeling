"""Susceptible-Infectious (SI) model."""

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
    rk4_integrate,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """SI model: dS/dt = -beta*r*S*I/N and dI/dt = beta*r*S*I/N.

    ``beta`` is the transmission probability per contact and ``r`` the contact
    rate, so the effective per-capita transmission rate is ``beta * r``.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_population("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.r = require_non_negative("r", cfg["r"])
        self.contact_rate = self.r
        self.S0 = require_non_negative("S0", cfg["S0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        check_population_balance(self.S0 + self.I0, self.N, "SI initial state")
        self.days = require_days(cfg["days"])
        self.dt = require_dt(cfg["dt"])

    @property
    def effective_rate(self) -> float:
        """Per-capita transmission rate beta * r."""
        return self.beta * self.r

    def _derivatives(self, y: np.ndarray) -> np.ndarray:
        susceptible, infectious = y
        new_infections = self.effective_rate * susceptible * infectious / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Run the simulation and return daily arrays for S and I (day 0..days)."""
        trajectory = rk4_integrate(
            self._derivatives, [self.S0, self.I0], self.days, self.dt
        )
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": trajectory[:, 0].copy(),
            "I": trajectory[:, 1].copy(),
        }
