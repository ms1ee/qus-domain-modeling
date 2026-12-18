"""Susceptible-Infectious (SI) model with contact-based transmission.

Equations (total population N constant):
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""
from __future__ import annotations

import numpy as np

from models.numerics import integrate_daily
from models.validation import (
    check_initial_conditions,
    check_population,
    check_time,
    require_number,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """SI model; ``run_simulation`` returns daily S and I values."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.r = cfg["r"]
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self.validate_parameters()

    def validate_parameters(self):
        """Check every parameter; raise ValueError with a specific message."""
        self.N = check_population(self.N)
        self.beta = require_number(
            "transmission rate beta", self.beta, minimum=0.0, maximum=100.0
        )
        self.r = require_number("contact rate r", self.r, minimum=0.0, maximum=1e4)
        initial = check_initial_conditions(self.N, {"S0": self.S0, "I0": self.I0})
        self.S0 = initial["S0"]
        self.I0 = initial["I0"]
        self.days, self.dt = check_time(self.days, self.dt)
        return True

    def run_simulation(self) -> dict:
        """Integrate the model and return daily values.

        Returns:
            Dict with keys "S" and "I" (numpy arrays, days 0..days).
        """
        self.validate_parameters()
        contact = self.beta * self.r
        population = self.N

        def rhs(_t, y):
            s, i = y
            new_cases = contact * s * i / population
            return np.array([-new_cases, new_cases])

        out = integrate_daily(rhs, [self.S0, self.I0], self.days, self.dt)
        return {"S": out[:, 0], "I": out[:, 1]}
