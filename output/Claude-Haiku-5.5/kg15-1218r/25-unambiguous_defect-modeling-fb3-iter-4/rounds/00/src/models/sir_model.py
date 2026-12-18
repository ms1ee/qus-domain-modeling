"""Susceptible-Infectious-Recovered (SIR) model."""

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

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,       # None -> N - I0 - R0
    "I0": 1,
    "R0": 0,          # initial number of recovered individuals
    "days": 100,
    "dt": 1.0,
}


class SIRModel(InfectiousDiseaseModel):
    """SIR model with mass-action transmission beta*S*I/N and recovery gamma*I.

    The basic reproduction number follows the PRD definition R0 = beta/gamma.
    Invalid parameters (negative transmission, zero or negative recovery rate,
    inconsistent initial counts) raise ``ValueError``.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive(cfg["N"], "N")
        self.beta = require_nonnegative(cfg["beta"], "beta")
        self.gamma = require_positive(cfg["gamma"], "gamma")
        self.I0 = require_nonnegative(cfg["I0"], "I0")
        self.R_initial = require_nonnegative(cfg["R0"], "R0")
        if cfg["S0"] is None:
            self.S0 = self.N - self.I0 - self.R_initial
        else:
            self.S0 = require_nonnegative(cfg["S0"], "S0")
        validate_initial_conditions(
            self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R_initial}
        )
        self.steps_per_day = steps_per_day(cfg["dt"])
        super().__init__("SIR", require_positive_int(cfg["days"], "days"))

    @property
    def basic_reproduction_number(self) -> float:
        """Basic reproduction number R0 = beta / gamma (PRD definition)."""
        return self.beta / self.gamma

    @property
    def effective_reproduction_number(self) -> float:
        """Reproduction number at the initial susceptible fraction, beta*S0/(N*gamma)."""
        return self.beta * self.S0 / (self.N * self.gamma)

    def _rhs(self, _t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SIR equations."""
        susceptible, infectious, _recovered = y
        infection = self.beta * susceptible * infectious / self.N
        recovery = self.gamma * infectious
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns
        -------
        dict with keys "S", "I", "R": numpy arrays, one value per day.
        """
        y0 = [self.S0, self.I0, self.R_initial]
        states = integrate_daily(self._rhs, y0, self.duration_days, self.steps_per_day)
        return {
            "S": states[:, 0].copy(),
            "I": states[:, 1].copy(),
            "R": states[:, 2].copy(),
        }
