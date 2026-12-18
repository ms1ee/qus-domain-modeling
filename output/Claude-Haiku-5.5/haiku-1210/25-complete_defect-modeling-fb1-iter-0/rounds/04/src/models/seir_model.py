"""Susceptible-Exposed-Infectious-Recovered (SEIR) epidemic model.

Dynamics (with force of infection lambda = beta * contact_rate * (I + k * E) * S / N):
    dS/dt = -lambda * S
    dE/dt =  lambda * S - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I
k = latent_infectivity measures infectiousness during the incubation (latent) period;
k = 0 reproduces the classical model. With the PRD defaults (contact_rate = 1) the
basic reproduction number is R0 = beta / gamma. A different contact_rate scales beta.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from .base import Model, merge_config, require_compartment_sum, require_positive, require_time_step
from .integrators import rk4_daily

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "contact_rate": 1.0,  # PRD parameters use beta directly; R0 = beta / gamma
    "S0": None,  # None -> N - E0 - I0 - R0
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "latent_infectivity": 0.0,
    "days": 160,
    "dt": 0.1,
}


class SEIRModel(Model):
    """SEIR model with optional infectiousness during the latent period."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        super().__init__("SEIR", cfg["N"], cfg["days"])
        self.beta = require_positive("beta", cfg["beta"], allow_zero=True)
        self.sigma = require_positive("sigma", cfg["sigma"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.contact_rate = require_positive("contact_rate", cfg["contact_rate"], allow_zero=True)
        self.latent_infectivity = require_positive(
            "latent_infectivity", cfg["latent_infectivity"], allow_zero=True
        )
        self.E0 = require_positive("E0", cfg["E0"], allow_zero=True)
        self.I0 = require_positive("I0", cfg["I0"], allow_zero=True)
        self.R0 = require_positive("R0 (initial recovered)", cfg["R0"], allow_zero=True)
        if cfg["S0"] is None:
            self.S0 = self.N - self.E0 - self.I0 - self.R0
        else:
            self.S0 = require_positive("S0", cfg["S0"], allow_zero=True)
        self.dt = require_time_step(cfg["dt"])
        self.R0_basic = self.beta * self.contact_rate / self.gamma

    def validate_initial_conditions(self) -> None:
        """Raise ValueError if the initial compartments do not sum to N."""
        require_compartment_sum(
            "SEIR initial conditions",
            self.N,
            {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0},
        )

    def _initial_state(self) -> np.ndarray:
        """Initial state vector [S, E, I, R]."""
        return np.array([self.S0, self.E0, self.I0, self.R0], dtype=float)

    def _deriv(self, t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SEIR equations."""
        s, e, i, _ = y
        force = self.beta * self.contact_rate * (i + self.latent_infectivity * e) * s / self.N
        return np.array(
            [
                -force,
                force - self.sigma * e,
                self.sigma * e - self.gamma * i,
                self.gamma * i,
            ]
        )

    def run_simulation(self) -> Dict[str, Any]:
        """Simulate the model.

        Returns arrays S, E, I, R, time (day 0..days) and the float R0_basic.
        """
        self.validate_initial_conditions()
        traj = rk4_daily(self._deriv, self._initial_state(), self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "R0_basic": float(self.R0_basic),
        }
