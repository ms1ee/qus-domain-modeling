"""Susceptible-Exposed-Infectious-Recovered (SEIR) model."""

from __future__ import annotations

import numpy as np

from models.base import InfectiousDiseaseModel, integrate_daily, merge_config
from validation import (
    require_nonnegative,
    require_positive,
    require_positive_int,
    steps_per_day,
    validate_initial_conditions,
)

# PRD parameters: beta=0.03, sigma=0.1, gamma=0.1, r=20, N=10000, S0=N-1, E0=0, I0=1, R0=0.
DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": None,        # None -> N - E0 - I0 - R0 (equals N-1 with the PRD values)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,       # "several months"
    "dt": 1.0,
    # Relative infectiousness of exposed individuals; 0 = no transmission in
    # the latent period (standard SEIR). Used by the latent-period comparison.
    "latent_infectiousness": 0.0,
}


class SEIRModel(InfectiousDiseaseModel):
    """SEIR model.

    Force of infection: beta*r*S*(I + k*E)/N, where k is ``latent_infectiousness``.
    The basic reproduction number is R0_basic = beta*r/gamma.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive(cfg["N"], "N")
        self.beta = require_nonnegative(cfg["beta"], "beta")
        self.sigma = require_nonnegative(cfg["sigma"], "sigma")
        self.gamma = require_positive(cfg["gamma"], "gamma")
        self.r = require_nonnegative(cfg["r"], "r")
        self.latent_infectiousness = require_nonnegative(
            cfg["latent_infectiousness"], "latent_infectiousness")
        self.E0 = require_nonnegative(cfg["E0"], "E0")
        self.I0 = require_nonnegative(cfg["I0"], "I0")
        self.R_initial = require_nonnegative(cfg["R0"], "R0")
        if cfg["S0"] is None:
            self.S0 = self.N - self.E0 - self.I0 - self.R_initial
        else:
            self.S0 = require_nonnegative(cfg["S0"], "S0")
        validate_initial_conditions(
            self.N,
            {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R_initial},
        )
        self.steps_per_day = steps_per_day(cfg["dt"])
        super().__init__("SEIR", require_positive_int(cfg["days"], "days"))

    @property
    def R0_basic(self) -> float:
        """Basic reproduction number beta*r/gamma."""
        return self.beta * self.r / self.gamma

    def _rhs(self, _t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SEIR equations."""
        susceptible, exposed, infectious, _recovered = y
        force = self.beta * self.r * susceptible * (
            infectious + self.latent_infectiousness * exposed) / self.N
        progression = self.sigma * exposed
        recovery = self.gamma * infectious
        return np.array([-force, force - progression, progression - recovery, recovery])

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns
        -------
        dict with keys "S", "E", "I", "R", "time" (numpy arrays, one value per
        day from day 0 to day ``duration_days``) and "R0_basic" (float).
        """
        y0 = [self.S0, self.E0, self.I0, self.R_initial]
        states = integrate_daily(self._rhs, y0, self.duration_days, self.steps_per_day)
        return {
            "S": states[:, 0].copy(),
            "E": states[:, 1].copy(),
            "I": states[:, 2].copy(),
            "R": states[:, 3].copy(),
            "time": np.arange(self.duration_days + 1, dtype=float),
            "R0_basic": float(self.R0_basic),
        }
