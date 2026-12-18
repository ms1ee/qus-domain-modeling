"""SEIR (Susceptible-Exposed-Infectious-Recovered) epidemic model."""

from __future__ import annotations

import math
from typing import Dict, Optional

import numpy as np

from models.base import (
    check_days,
    check_dt,
    check_nonnegative,
    check_positive,
    integrate_rk4,
    merge_config,
    to_finite_float,
)

# PRD defaults: N=10000, S0=N-1, E0=0, I0=1, R0=0.
DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "S0": 9999.0,
    "E0": 0.0,
    "I0": 1.0,
    "R0": 0.0,
    "days": 160,
    "dt": 0.1,
    "latent_infectious": 0.0,
}


class SEIRModel:
    """SEIR model with optional infectiousness during the latent (exposed) period.

    Force of infection: beta * r * S * (I + latent_infectious * E) / N.
    ``latent_infectious=0`` means exposed individuals do not transmit.
    """

    def __init__(self, config: Optional[dict] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        if config is not None and "S0" not in config:
            # Derive S0 from the other initial states when the caller did not give it.
            cfg["S0"] = (
                to_finite_float("N", cfg["N"])
                - to_finite_float("E0", cfg["E0"])
                - to_finite_float("I0", cfg["I0"])
                - to_finite_float("R0", cfg["R0"])
            )
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.sigma = check_nonnegative("sigma", cfg["sigma"])
        self.gamma = check_nonnegative("gamma", cfg["gamma"])
        self.r = check_nonnegative("r", cfg["r"])
        self.latent_infectious = check_nonnegative(
            "latent_infectious", cfg["latent_infectious"]
        )
        self.S0 = check_nonnegative("S0", cfg["S0"])
        self.E0 = check_nonnegative("E0", cfg["E0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.R0 = check_nonnegative("R0", cfg["R0"])
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        total = self.S0 + self.E0 + self.I0 + self.R0
        if abs(total - self.N) > 1e-6 * max(1.0, self.N):
            raise ValueError(
                f"initial conditions S0+E0+I0+R0={total} must equal N={self.N}"
            )

    @property
    def basic_reproduction_number(self) -> float:
        """R0 = beta*r*(1/gamma + latent_infectious/sigma); infinite when undefined."""
        coefficient = self.beta * self.r
        if coefficient == 0:
            return 0.0
        if self.gamma <= 0:
            return math.inf
        term = 1.0 / self.gamma
        if self.latent_infectious > 0:
            if self.sigma <= 0:
                return math.inf
            term += self.latent_infectious / self.sigma
        return coefficient * term

    def run_simulation(self) -> Dict[str, object]:
        """Integrate the SEIR model and return daily arrays plus R0_basic."""
        coefficient = self.beta * self.r
        population = self.N
        sigma, gamma, latent = self.sigma, self.gamma, self.latent_infectious

        def derivatives(state: np.ndarray) -> np.ndarray:
            s_val, e_val, i_val, _ = state
            force = coefficient * s_val * (i_val + latent * e_val) / population
            return np.array(
                [
                    -force,
                    force - sigma * e_val,
                    sigma * e_val - gamma * i_val,
                    gamma * i_val,
                ]
            )

        trajectory = integrate_rk4(
            derivatives, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt
        )
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": trajectory[:, 0].copy(),
            "E": trajectory[:, 1].copy(),
            "I": trajectory[:, 2].copy(),
            "R": trajectory[:, 3].copy(),
            "R0_basic": float(self.basic_reproduction_number),
        }
