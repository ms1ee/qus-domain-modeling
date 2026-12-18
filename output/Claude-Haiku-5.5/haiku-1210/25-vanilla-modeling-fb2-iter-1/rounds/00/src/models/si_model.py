"""Deterministic SI (Susceptible-Infectious) model."""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from models.integrator import rk4_integrate
from models.validation import raise_if_invalid, validate_config
from project_config import DEFAULT_SI_CONFIG


class SIModel:
    """SI model with bilinear incidence: dI/dt = beta * r * S * I / N.

    Configuration keys: N, beta, r, S0, I0, days, dt.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        if config is not None and not isinstance(config, dict):
            raise ValueError("config must be a dictionary or None")
        cfg = {**DEFAULT_SI_CONFIG, **(config or {})}
        raise_if_invalid(
            validate_config(cfg, nonnegative=("beta", "r"), compartments=("S0", "I0"))
        )
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.r = float(cfg["r"])
        self.initial_susceptible = float(cfg["S0"])
        self.initial_infectious = float(cfg["I0"])
        self.simulation_days = int(cfg["days"])
        self.dt = float(cfg["dt"])

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Integrate the SI model and return daily values of S and I."""
        population = float(self.N)
        contact_rate = self.beta * self.r

        def rhs(_t: float, y: np.ndarray) -> np.ndarray:
            s, i = y
            infection = contact_rate * s * i / population
            return np.array([-infection, infection])

        traj = rk4_integrate(
            rhs,
            [self.initial_susceptible, self.initial_infectious],
            self.simulation_days,
            self.dt,
        )
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy()}
