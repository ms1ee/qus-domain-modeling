"""Susceptible-Exposed-Infectious-Recovered (SEIR) model with contact rate r.

Force of infection: beta * r * S * (I + latent_infectivity * E) / N
    dS/dt = -lambda
    dE/dt =  lambda - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

``latent_infectivity`` (default 0) lets exposed individuals transmit during the
incubation period; it is used by the latent-period comparison study.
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
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": None,       # None -> N - E0 - I0 - R0 (equals N - 1 with the defaults)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,
    "dt": 0.1,
    "latent_infectivity": 0.0,
}


class SEIRModel:
    """Deterministic SEIR model with contact-rate-scaled transmission."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.sigma = require_positive("sigma", cfg["sigma"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.r = require_nonnegative("r", cfg["r"])
        self.E0 = require_nonnegative("E0", cfg["E0"])
        self.I0 = require_nonnegative("I0", cfg["I0"])
        self.R0_init = require_nonnegative("R0", cfg["R0"])
        self.latent_infectivity = require_nonnegative(
            "latent_infectivity", cfg["latent_infectivity"]
        )
        if cfg.get("S0") is None:
            self.S0 = self.N - self.E0 - self.I0 - self.R0_init
        else:
            self.S0 = require_nonnegative("S0", cfg["S0"])
        self.days = require_days(cfg["days"])
        self.dt = require_dt(cfg["dt"])
        check_population_sum(
            {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0_init},
            self.N,
            "SEIR model",
        )
        self.R0_basic = self.beta * self.r / self.gamma
        self.config = cfg

    def derivatives(self, y):
        """Right-hand side of the SEIR system for state ``y = [S, E, I, R]``."""
        S, E, I, _ = y
        force = self.beta * self.r * S * (I + self.latent_infectivity * E) / self.N
        progression = self.sigma * E
        recovery = self.gamma * I
        return np.array([-force, force - progression, progression - recovery, recovery])

    def run_simulation(self):
        """Run the model; returns S, E, I, R, time (days) and the basic reproduction number."""
        init = [self.S0, self.E0, self.I0, self.R0_init]
        traj = rk4_integrate(self.derivatives, init, self.days, self.dt)
        return {
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.R0_basic),
        }
