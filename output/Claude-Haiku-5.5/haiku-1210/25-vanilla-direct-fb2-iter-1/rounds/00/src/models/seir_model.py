"""SEIR (Susceptible-Exposed-Infectious-Recovered) model.

Force of infection: beta * r * S * (I + k*E) / N, where k is the
"latent_infectiousness" factor (0 means exposed people are not infectious).
The basic reproduction number is beta*r*(k/sigma + 1/gamma).
"""

from __future__ import annotations

from typing import Dict, Optional

import numpy as np

from .common import (
    require_non_negative,
    require_population_balance,
    require_positive,
    require_time_settings,
    rk4_integrate,
)

DEFAULT_CONFIG: Dict[str, object] = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": None,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """Deterministic SEIR model integrated with RK4."""

    def __init__(self, config: Optional[Dict[str, object]] = None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.sigma = require_positive("sigma", cfg["sigma"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.r = require_non_negative("r", cfg["r"])
        self.latent_infectiousness = require_non_negative(
            "latent_infectiousness", cfg["latent_infectiousness"]
        )
        self.E0 = require_non_negative("E0", cfg["E0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R0_init = require_non_negative("R0", cfg["R0"])
        if cfg["S0"] is None:
            self.S0 = require_non_negative("S0", self.N - self.E0 - self.I0 - self.R0_init)
        else:
            self.S0 = require_non_negative("S0", cfg["S0"])
        require_population_balance(
            {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0_init}, self.N
        )
        self.days, self.dt = require_time_settings(cfg["days"], cfg["dt"])
        self.config = cfg

    def basic_reproduction_number(self) -> float:
        """Return the basic reproduction number of the SEIR system."""
        return self.beta * self.r * (
            self.latent_infectiousness / self.sigma + 1.0 / self.gamma
        )

    def _rhs(self, _t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SEIR equations."""
        susceptible, exposed, infected, _recovered = y
        force = self.beta * self.r * susceptible * (
            infected + self.latent_infectiousness * exposed
        ) / self.N
        return np.array([
            -force,
            force - self.sigma * exposed,
            self.sigma * exposed - self.gamma * infected,
            self.gamma * infected,
        ])

    def run_simulation(self) -> Dict[str, object]:
        """Run the simulation and return daily S, E, I, R, time and R0_basic."""
        trajectory = rk4_integrate(
            self._rhs, [self.S0, self.E0, self.I0, self.R0_init], self.days, self.dt
        )
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": trajectory[:, 0],
            "E": trajectory[:, 1],
            "I": trajectory[:, 2],
            "R": trajectory[:, 3],
            "R0_basic": float(self.basic_reproduction_number()),
        }
