"""Susceptible-Infectious-Recovered (SIR) model.

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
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
    "N": 10000.0,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,      # None -> N - I0 - R0
    "I0": 1.0,
    "R0": 0.0,       # initial number of recovered individuals (not the reproduction number)
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """Deterministic SIR model; invalid parameters raise ValueError in the constructor."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.I0 = require_nonnegative("I0", cfg["I0"])
        self.R0_init = require_nonnegative("R0", cfg["R0"])
        if cfg.get("S0") is None:
            self.S0 = self.N - self.I0 - self.R0_init
        else:
            self.S0 = require_nonnegative("S0", cfg["S0"])
        self.days = require_days(cfg["days"])
        self.dt = require_dt(cfg["dt"])
        check_population_sum(
            {"S0": self.S0, "I0": self.I0, "R0": self.R0_init}, self.N, "SIR model"
        )
        # Basic reproduction number R0 = beta / gamma (gamma > 0 guaranteed above).
        self.basic_reproduction_number = self.beta / self.gamma
        self.config = cfg

    def derivatives(self, y):
        """Right-hand side of the SIR system for state ``y = [S, I, R]``."""
        S, I, _ = y
        infection = self.beta * S * I / self.N
        recovery = self.gamma * I
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self):
        """Run the model; returns arrays ``S``, ``I`` and ``R`` (days 0..days)."""
        init = [self.S0, self.I0, self.R0_init]
        traj = rk4_integrate(self.derivatives, init, self.days, self.dt)
        return {"S": traj[:, 0], "I": traj[:, 1], "R": traj[:, 2]}
