"""SEIR (Susceptible-Exposed-Infectious-Recovered) epidemic model."""

import math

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
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": None,   # default: N - E0 - I0 - R0 (= N - 1 with PRD defaults)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,  # several months
    "dt": 0.1,
}


class SEIRModel:
    """SEIR model with contact-based force of infection ``beta * r * I / N``.

    Equations::

        lambda = beta * r * I / N
        dS/dt = -lambda * S
        dE/dt =  lambda * S - sigma * E
        dI/dt =  sigma * E - gamma * I
        dR/dt =  gamma * I
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.sigma = require_non_negative("sigma", cfg["sigma"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.r = require_non_negative("r", cfg["r"])
        self.E0 = require_non_negative("E0", cfg["E0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R0 = require_non_negative("R0", cfg["R0"])
        if cfg["S0"] is None:
            s0_value = self.N - self.E0 - self.I0 - self.R0
        else:
            s0_value = cfg["S0"]
        self.S0 = require_non_negative("S0", s0_value)
        check_initial_total(
            self.S0 + self.E0 + self.I0 + self.R0, self.N, "S0 + E0 + I0 + R0"
        )
        self.days = require_days("days", cfg["days"])
        self.dt = require_positive("dt", cfg["dt"])
        self.R0_basic = self.beta * self.r / self.gamma

    def _derivative(self, y):
        """Right-hand side of the SEIR equations."""
        s, e, i, _ = y
        lam = self.beta * self.r * i / self.N
        new_exposed = lam * s
        return np.array([
            -new_exposed,
            new_exposed - self.sigma * e,
            self.sigma * e - self.gamma * i,
            self.gamma * i,
        ])

    def run_simulation(self):
        """Integrate the model.

        Returns
        -------
        dict
            ``"S"``, ``"E"``, ``"I"``, ``"R"`` and ``"time"`` arrays, plus
            ``"R0_basic"`` (float, ``beta * r / gamma``).
        """
        result = integrate_daily(
            self._derivative,
            [self.S0, self.E0, self.I0, self.R0],
            self.days,
            self.dt,
        )
        time = np.arange(self.days + 1, dtype=float)
        r0_value = float(self.R0_basic) if math.isfinite(self.R0_basic) else float("inf")
        return {
            "S": result[:, 0].copy(),
            "E": result[:, 1].copy(),
            "I": result[:, 2].copy(),
            "R": result[:, 3].copy(),
            "time": time,
            "R0_basic": r0_value,
        }


def require_non_negative_attr(value):  # pragma: no cover - small helper kept for clarity
    """Placeholder kept private to avoid unused-import warnings."""
    return value
