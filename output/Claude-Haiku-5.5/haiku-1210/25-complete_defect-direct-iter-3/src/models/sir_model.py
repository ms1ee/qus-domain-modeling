"""Susceptible-Infectious-Recovered (SIR) model.

Equations:
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
The basic reproduction number is R0 = beta / gamma, as defined in the PRD.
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
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,  # None -> N - I0 - R0
    "I0": 1,
    "R0": 0,  # initial recovered count
    "days": 100,
    "dt": 1.0,
}


class SIRModel:
    """Deterministic SIR model with RK4 integration."""

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        self.N = ensure_positive("N", cfg["N"])
        self.beta = ensure_nonnegative("beta", cfg["beta"])
        self.gamma = ensure_positive("gamma", cfg["gamma"])
        self.I0 = ensure_nonnegative("I0", cfg["I0"])
        self.initial_recovered = ensure_nonnegative("R0", cfg["R0"])
        if cfg.get("S0") is None:
            self.S0 = self.N - self.I0 - self.initial_recovered
        else:
            self.S0 = ensure_nonnegative("S0", cfg["S0"])
        ensure_compartments_within_population(
            self.N, {"S0": self.S0, "I0": self.I0, "R0": self.initial_recovered}
        )
        self.days = ensure_positive_int("days", cfg["days"])
        self.dt = ensure_positive("dt", cfg["dt"])
        self.basic_reproduction_number = self.beta / self.gamma
        self.S: np.ndarray | None = None
        self.I: np.ndarray | None = None
        self.R: np.ndarray | None = None
        self.time: np.ndarray | None = None

    def run_simulation(self) -> dict[str, Any]:
        """Run the simulation and return ``S``, ``I``, ``R``, ``time`` and ``R0_basic``."""
        beta, gamma, population = self.beta, self.gamma, self.N

        def rhs(y: np.ndarray) -> np.ndarray:
            s, i, _ = y
            new_infections = beta * s * i / population
            recoveries = gamma * i
            return np.array([-new_infections, new_infections - recoveries, recoveries])

        trajectory = rk4_integrate(
            rhs, [self.S0, self.I0, self.initial_recovered], self.days, self.dt
        )
        self.S = trajectory[:, 0].copy()
        self.I = trajectory[:, 1].copy()
        self.R = trajectory[:, 2].copy()
        self.time = np.arange(self.days + 1, dtype=float)
        return {
            "S": self.S,
            "I": self.I,
            "R": self.R,
            "time": self.time,
            "R0_basic": float(self.basic_reproduction_number),
        }
