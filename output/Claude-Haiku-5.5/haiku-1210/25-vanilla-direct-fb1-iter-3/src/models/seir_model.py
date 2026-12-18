"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Force of infection: lambda = beta * r * (I + eps * E) / N, where eps is the
"latent_infectiousness" (0 = exposed individuals are not infectious).

    dS/dt = -lambda * S
    dE/dt = lambda * S - sigma * E
    dI/dt = sigma * E - gamma * I
    dR/dt = gamma * I
"""

from __future__ import annotations

import logging

import numpy as np

import config as project_config
import validation
from models._integrator import integrate_rk4

logger = logging.getLogger(__name__)


class SEIRModel:
    """SEIR model returning daily S, E, I, R arrays."""

    def __init__(self, config=None):
        params = project_config.resolve_config("seir", config,
                                               derive_s0_from=("E0", "I0", "R0"))
        validation.validate_seir_config(params)
        self.config = params
        self.N = params["N"]
        self.beta = float(params["beta"])
        self.sigma = float(params["sigma"])
        self.gamma = float(params["gamma"])
        self.r = float(params["r"])
        self.latent_infectiousness = float(params.get("latent_infectiousness", 0.0))
        self.S0 = float(params["S0"])
        self.E0 = float(params["E0"])
        self.I0 = float(params["I0"])
        self.R0 = float(params["R0"])  # initial recovered count
        self.days = int(params["days"])
        self.dt = float(params["dt"])

    def basic_reproduction_number(self) -> float:
        """R0 = beta * r * (1/gamma + eps/sigma)."""
        return self.beta * self.r * (1.0 / self.gamma + self.latent_infectiousness / self.sigma)

    def _derivatives(self, y: np.ndarray) -> np.ndarray:
        S, E, I, _ = y
        force = self.beta * self.r * (I + self.latent_infectiousness * E) / self.N
        infection = force * S
        progression = self.sigma * E
        recovery = self.gamma * I
        return np.array([-infection, infection - progression, progression - recovery, recovery])

    def run_simulation(self) -> dict:
        """Run the simulation; returns S, E, I, R, time arrays and "R0_basic"."""
        y = integrate_rk4(self._derivatives,
                          [self.S0, self.E0, self.I0, self.R0], self.days, self.dt)
        result = {
            "time": np.arange(self.days + 1),
            "S": y[:, 0].copy(),
            "E": y[:, 1].copy(),
            "I": y[:, 2].copy(),
            "R": y[:, 3].copy(),
            "R0_basic": float(self.basic_reproduction_number()),
        }
        issues = validation.check_result_consistency(
            {k: result[k] for k in ("S", "E", "I", "R")}, self.N)
        for issue in issues:
            logger.warning("SEIR result consistency: %s", issue)
        return result
