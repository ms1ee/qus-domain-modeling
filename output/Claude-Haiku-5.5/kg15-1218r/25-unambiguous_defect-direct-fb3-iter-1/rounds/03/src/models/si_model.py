"""Susceptible-Infectious (SI) model.

Equations (contact-based mass action, contact rate r):
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""
from __future__ import annotations

import numpy as np

from models._ode import rk4_integrate
from validation import (
    check_population_sum,
    merge_config,
    require_days,
    require_dt,
    require_nonnegative,
    require_positive,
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


class SIModel:
    """Deterministic SI model integrated with a fixed-step RK4 scheme."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.r = require_nonnegative("r", cfg["r"])
        self.S0 = require_nonnegative("S0", cfg["S0"])
        self.I0 = require_nonnegative("I0", cfg["I0"])
        self.days = require_days(cfg["days"])
        self.dt = require_dt(cfg["dt"])
        check_population_sum({"S0": self.S0, "I0": self.I0}, self.N, "SI model")
        self.config = cfg

    def derivatives(self, y):
        """Right-hand side of the SI system for state ``y = [S, I]``."""
        S, I = y
        infection = self.beta * self.r * S * I / self.N
        return np.array([-infection, infection])

    def run_simulation(self):
        """Run the model; returns arrays ``S`` and ``I`` with one value per day (0..days)."""
        traj = rk4_integrate(self.derivatives, [self.S0, self.I0], self.days, self.dt)
        return {"S": traj[:, 0], "I": traj[:, 1]}
