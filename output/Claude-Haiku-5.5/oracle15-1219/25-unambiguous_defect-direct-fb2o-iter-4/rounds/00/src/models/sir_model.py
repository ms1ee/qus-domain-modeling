"""SIR (Susceptible-Infectious-Recovered) epidemic model."""

import numpy as np

from ._validation import (
    check_initial_total,
    merge_config,
    require_days,
    require_non_negative,
    require_number,
    require_positive,
)
from .integrator import integrate_daily

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,   # default: N - I0 - R0
    "I0": 1,
    "R0": 0,      # initial recovered count
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """SIR model.

    Equations::

        dS/dt = -beta * S * I / N
        dI/dt =  beta * S * I / N - gamma * I
        dR/dt =  gamma * I

    Invalid parameters raise ``ValueError`` with a descriptive message:
    negative transmission rates, non-positive recovery rates (which would make
    R0 undefined) and inconsistent initial conditions.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        gamma = require_number("gamma", cfg["gamma"])
        if gamma <= 0:
            raise ValueError(
                "recovery rate gamma must be positive "
                f"(got {gamma}); the basic reproduction number beta/gamma "
                "is undefined for a non-positive recovery rate"
            )
        self.gamma = gamma
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R0 = require_non_negative("R0", cfg["R0"])
        if cfg["S0"] is None:
            s0_value = self.N - self.I0 - self.R0
        else:
            s0_value = cfg["S0"]
        self.S0 = require_non_negative("S0", s0_value)
        check_initial_total(self.S0 + self.I0 + self.R0, self.N, "S0 + I0 + R0")
        self.days = require_days("days", cfg["days"])
        self.dt = require_positive("dt", cfg["dt"])
        self.R0_basic = self.beta / self.gamma

    def _derivative(self, y):
        """Right-hand side of the SIR equations."""
        s, i, _ = y
        flow = self.beta * s * i / self.N
        return np.array([-flow, flow - self.gamma * i, self.gamma * i])

    def run_simulation(self):
        """Integrate the model.

        Returns
        -------
        dict
            ``"S"``, ``"I"`` and ``"R"`` arrays with one value per day.
        """
        result = integrate_daily(
            self._derivative,
            [self.S0, self.I0, self.R0],
            self.days,
            self.dt,
        )
        return {
            "S": result[:, 0].copy(),
            "I": result[:, 1].copy(),
            "R": result[:, 2].copy(),
        }
