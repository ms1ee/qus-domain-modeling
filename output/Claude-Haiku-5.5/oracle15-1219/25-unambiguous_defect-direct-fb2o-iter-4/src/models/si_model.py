"""Classic SI (Susceptible-Infectious) epidemic model."""

import numpy as np

from ._validation import (
    check_initial_total,
    merge_config,
    require_days,
    require_non_negative,
    require_positive,
)
from .integrator import integrate_daily

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


class SIModel:
    """SI model with contact-based transmission.

    Equations::

        dS/dt = -beta * r * S * I / N
        dI/dt =  beta * r * S * I / N
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.r = require_non_negative("r", cfg["r"])
        self.S0 = require_non_negative("S0", cfg["S0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.days = require_days("days", cfg["days"])
        self.dt = require_positive("dt", cfg["dt"])
        check_initial_total(self.S0 + self.I0, self.N, "S0 + I0")

    def _derivative(self, y):
        """Right-hand side of the SI equations."""
        s, i = y
        flow = self.beta * self.r * s * i / self.N
        return np.array([-flow, flow])

    def run_simulation(self):
        """Integrate the model.

        Returns
        -------
        dict
            ``"S"`` and ``"I"`` arrays with one value per day (day 0 .. days).
        """
        result = integrate_daily(
            self._derivative, [self.S0, self.I0], self.days, self.dt
        )
        return {"S": result[:, 0].copy(), "I": result[:, 1].copy()}
