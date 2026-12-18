"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations:
    force = beta * (I + latent_infectivity * E) * S / N
    dS/dt = -force
    dE/dt =  force - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

``latent_infectivity`` = 0 means exposed individuals are not infectious; a positive
value makes the incubation period infectious with that relative weight.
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
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": None,  # None -> N - E0 - I0 - R0 (gives 9999 for PRD defaults)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "latent_infectivity": 0.0,
}


class SEIRModel:
    """Deterministic SEIR model with RK4 integration."""

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        self.N = ensure_positive("N", cfg["N"])
        self.beta = ensure_nonnegative("beta", cfg["beta"])
        self.sigma = ensure_positive("sigma", cfg["sigma"])
        self.gamma = ensure_positive("gamma", cfg["gamma"])
        self.E0 = ensure_nonnegative("E0", cfg["E0"])
        self.I0 = ensure_nonnegative("I0", cfg["I0"])
        self.initial_recovered = ensure_nonnegative("R0", cfg["R0"])
        self.latent_infectivity = ensure_nonnegative("latent_infectivity", cfg["latent_infectivity"])
        if cfg.get("S0") is None:
            self.S0 = self.N - self.E0 - self.I0 - self.initial_recovered
        else:
            self.S0 = ensure_nonnegative("S0", cfg["S0"])
        ensure_compartments_within_population(
            self.N,
            {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.initial_recovered},
        )
        self.days = ensure_positive_int("days", cfg["days"])
        self.dt = ensure_positive("dt", cfg["dt"])
        self.R0_basic = self.beta / self.gamma
        self.S: np.ndarray | None = None
        self.E: np.ndarray | None = None
        self.I: np.ndarray | None = None
        self.R: np.ndarray | None = None
        self.time: np.ndarray | None = None

    def run_simulation(self) -> dict[str, Any]:
        """Run the simulation and return ``S``, ``E``, ``I``, ``R``, ``time`` and ``R0_basic``."""
        beta, sigma, gamma = self.beta, self.sigma, self.gamma
        population = self.N
        latent = self.latent_infectivity

        def rhs(y: np.ndarray) -> np.ndarray:
            s, e, i, _ = y
            force = beta * (i + latent * e) * s / population
            return np.array([-force, force - sigma * e, sigma * e - gamma * i, gamma * i])

        trajectory = rk4_integrate(
            rhs, [self.S0, self.E0, self.I0, self.initial_recovered], self.days, self.dt
        )
        self.S = trajectory[:, 0].copy()
        self.E = trajectory[:, 1].copy()
        self.I = trajectory[:, 2].copy()
        self.R = trajectory[:, 3].copy()
        self.time = np.arange(self.days + 1, dtype=float)
        return {
            "S": self.S,
            "E": self.E,
            "I": self.I,
            "R": self.R,
            "time": self.time,
            "R0_basic": float(self.R0_basic),
        }
