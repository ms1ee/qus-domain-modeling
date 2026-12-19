"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations (contact-based):
    lambda = beta * r * (I + k * E) / N     (k: infectiousness during latency)
    dS/dt = -lambda * S
    dE/dt =  lambda * S - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I
Basic reproduction number: R0 = beta * r * (k / sigma + 1 / gamma).
With k = 0 this reduces to beta * r / gamma.
"""
from __future__ import annotations

import logging
from typing import Dict, Optional

import numpy as np

from models.base import (
    InfectiousDiseaseModel,
    merge_config,
    require_days,
    require_dt,
    require_non_negative,
    require_positive,
    rk4_integrate,
)
from settings import DEFAULT_CONFIG

logger = logging.getLogger(__name__)


class SEIRModel(InfectiousDiseaseModel):
    """SEIR epidemic model with optional infectiousness during the latent period."""

    def __init__(self, config: Optional[dict] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG["seir"], config)
        population = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.sigma = require_positive("sigma", cfg["sigma"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.contact_rate = require_non_negative("r", cfg["r"])
        self.latent_infectiousness = require_non_negative(
            "latent_infectiousness", cfg.get("latent_infectiousness", 0.0)
        )
        self.E0 = require_non_negative("E0", cfg["E0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.initial_recovered = require_non_negative("R0", cfg["R0"])
        s0_value = cfg["S0"] if cfg["S0"] is not None else (
            population - self.E0 - self.I0 - self.initial_recovered
        )
        self.S0 = require_non_negative("S0", s0_value)
        if abs(self.S0 + self.E0 + self.I0 + self.initial_recovered - population) > 1e-6 * population:
            raise ValueError("S0 + E0 + I0 + R0 must equal N")
        self.days = require_days(cfg["days"])
        self.dt = require_dt(cfg["dt"])
        self.N = population
        self.basic_reproduction_number = self.beta * self.contact_rate * (
            self.latent_infectiousness / self.sigma + 1.0 / self.gamma
        )
        super().__init__("SEIR", population, self.days)

    def _rhs(self, _t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SEIR equations."""
        s, e, i, _r = y
        force = self.beta * self.contact_rate * (i + self.latent_infectiousness * e) / self.N
        new_exposures = force * s
        return np.array([
            -new_exposures,
            new_exposures - self.sigma * e,
            self.sigma * e - self.gamma * i,
            self.gamma * i,
        ])

    def run_simulation(self) -> Dict[str, object]:
        """Run the simulation.

        Returns arrays "S", "E", "I", "R", "time" (days) and the float
        "R0_basic" (basic reproduction number).
        """
        y = rk4_integrate(
            self._rhs,
            [self.S0, self.E0, self.I0, self.initial_recovered],
            self.days,
            self.dt,
        )
        logger.info("SEIR simulation finished: R0 = %.3f", self.basic_reproduction_number)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": y[:, 0].copy(),
            "E": y[:, 1].copy(),
            "I": y[:, 2].copy(),
            "R": y[:, 3].copy(),
            "R0_basic": float(self.basic_reproduction_number),
        }
