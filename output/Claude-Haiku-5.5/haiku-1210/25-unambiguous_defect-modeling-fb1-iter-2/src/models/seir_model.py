"""Deterministic SEIR (Susceptible-Exposed-Infectious-Recovered) model.

Force of infection: beta * r * S * (I + k * E) / N, where k is the
``latent_infectivity`` (0 = exposed individuals are not infectious).
"""

from __future__ import annotations

from typing import Dict, Optional

import numpy as np

from models.common import integrate_fixed_step
from validation import (
    require_non_negative,
    require_population_split,
    require_positive,
    require_time_settings,
)

DEFAULT_CONFIG = {
    "N": 10000.0,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "E0": 0.0,
    "I0": 1.0,
    "R0": 0.0,
    "days": 180,
    "dt": 0.1,
    "latent_infectivity": 0.0,
}


class SEIRModel:
    """SEIR model with contact rate r and optional latent-period infectiousness."""

    def __init__(self, config: Optional[Dict] = None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.sigma = require_positive("sigma", cfg["sigma"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.r = require_non_negative("r", cfg["r"])
        self.latent_infectivity = require_non_negative(
            "latent_infectivity", cfg["latent_infectivity"]
        )
        e0 = require_non_negative("E0", cfg["E0"])
        i0 = require_non_negative("I0", cfg["I0"])
        r0 = require_non_negative("R0", cfg["R0"])
        s0 = cfg.get("S0")
        if s0 is None:
            s0 = self.N - e0 - i0 - r0
        split = require_population_split(
            self.N, {"S0": s0, "E0": e0, "I0": i0, "R0": r0}
        )
        self.S0 = split["S0"]
        self.E0 = split["E0"]
        self.I0 = split["I0"]
        self.R0_initial = split["R0"]
        self.days, self.dt = require_time_settings(cfg["days"], cfg["dt"])
        self.result: Optional[Dict[str, object]] = None

    @property
    def basic_reproduction_number(self) -> float:
        """R0 = beta * r * (k / sigma + 1 / gamma)."""
        return self.beta * self.r * (
            self.latent_infectivity / self.sigma + 1.0 / self.gamma
        )

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SEIR equations."""
        s, e, i, _ = y
        force = self.beta * self.r * s * (i + self.latent_infectivity * e) / self.N
        progression = self.sigma * e
        recovery = self.gamma * i
        return np.array([-force, force - progression, progression - recovery, recovery])

    def run_simulation(self) -> Dict[str, object]:
        """Run the simulation.

        Returns arrays S, E, I, R, time (days + 1 entries) and the float
        ``R0_basic``.
        """
        traj = integrate_fixed_step(
            self._rhs, [self.S0, self.E0, self.I0, self.R0_initial], self.days, self.dt
        )
        self.result = {
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
        return dict(self.result)
