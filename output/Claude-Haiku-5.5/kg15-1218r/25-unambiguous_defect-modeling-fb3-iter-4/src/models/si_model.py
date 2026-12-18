"""Susceptible-Infectious (SI) model."""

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
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel(InfectiousDiseaseModel):
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = +beta*r*S*I/N.

    ``beta`` is the transmission probability per contact and ``r`` the contact
    rate, so their product is the effective contact transmission rate.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive(cfg["N"], "N")
        self.beta = require_nonnegative(cfg["beta"], "beta")
        self.r = require_nonnegative(cfg["r"], "r")
        self.initial_susceptible = require_nonnegative(cfg["S0"], "S0")
        self.initial_infectious = require_nonnegative(cfg["I0"], "I0")
        validate_initial_conditions(
            self.N, {"S0": self.initial_susceptible, "I0": self.initial_infectious}
        )
        self.steps_per_day = steps_per_day(cfg["dt"])
        super().__init__("SI", require_positive_int(cfg["days"], "days"))

    def _rhs(self, _t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI equations."""
        susceptible, infectious = y
        infection = self.beta * self.r * susceptible * infectious / self.N
        return np.array([-infection, infection])

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns
        -------
        dict with keys "S" and "I": numpy arrays with one value per day from
        day 0 to day ``duration_days``.
        """
        y0 = [self.initial_susceptible, self.initial_infectious]
        states = integrate_daily(self._rhs, y0, self.duration_days, self.steps_per_day)
        return {"S": states[:, 0].copy(), "I": states[:, 1].copy()}
