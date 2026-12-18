"""Susceptible-Infectious (SI) model.

Equations (frequency dependent contact form, contact rate r and transmission beta):
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

from __future__ import annotations

from typing import Any

import numpy as np

from numerics import rk4_integrate
from validation import (
    ensure_compartments_within_population,
    ensure_nonnegative,
    ensure_positive,
    ensure_positive_int,
    merge_config,
)

DEFAULT_CONFIG: dict[str, Any] = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """Deterministic SI model integrated with a fixed-step RK4 scheme."""

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        self.N = ensure_positive("N", cfg["N"])
        self.beta = ensure_nonnegative("beta", cfg["beta"])
        self.r = ensure_nonnegative("r", cfg["r"])
        self.S0 = ensure_nonnegative("S0", cfg["S0"])
        self.I0 = ensure_nonnegative("I0", cfg["I0"])
        self.days = ensure_positive_int("days", cfg["days"])
        self.dt = ensure_positive("dt", cfg["dt"])
        ensure_compartments_within_population(self.N, {"S0": self.S0, "I0": self.I0})
        self.S: np.ndarray | None = None
        self.I: np.ndarray | None = None
        self.time: np.ndarray | None = None

    def run_simulation(self) -> dict[str, np.ndarray]:
        """Run the simulation and return arrays ``S``, ``I`` and ``time`` (day 0..days)."""
        contact_rate = self.beta * self.r
        population = self.N

        def rhs(y: np.ndarray) -> np.ndarray:
            s, i = y
            new_infections = contact_rate * s * i / population
            return np.array([-new_infections, new_infections])

        trajectory = rk4_integrate(rhs, [self.S0, self.I0], self.days, self.dt)
        self.S = trajectory[:, 0].copy()
        self.I = trajectory[:, 1].copy()
        self.time = np.arange(self.days + 1, dtype=float)
        return {"S": self.S, "I": self.I, "time": self.time}
