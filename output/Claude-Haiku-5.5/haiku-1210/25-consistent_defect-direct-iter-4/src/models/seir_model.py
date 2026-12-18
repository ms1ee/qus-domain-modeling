"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Dynamics with contact rate r:
    dS/dt = -beta * r * S * I / N
    dE/dt =  beta * r * S * I / N - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I
Basic reproduction number R0 = beta * r / gamma.
"""

import math

import numpy as np

from .integrator import rk4_daily
from .param_checks import (check_population, check_time_parameters,
                           require_non_negative, require_positive, to_float)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": None,   # defaults to N - E0 - I0 - R0 (= N-1 with the defaults)
    "E0": 0,
    "I0": 1,
    "R0": 0,      # initial number of recovered individuals
    "days": 160,
    "dt": 1.0,
}


class SEIRModel:
    """SEIR model integrated with a fixed-step RK4 scheme."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = require_positive("population N", cfg["N"])
        self.beta = require_non_negative("transmission rate beta", cfg["beta"])
        self.sigma = require_non_negative("incubation-to-infection rate sigma", cfg["sigma"])
        self.gamma = require_non_negative("recovery rate gamma", cfg["gamma"])
        self.contact_rate = require_non_negative("contact rate r", cfg["r"])
        self.E0 = require_non_negative("initial exposed E0", cfg["E0"])
        self.I0 = require_non_negative("initial infected I0", cfg["I0"])
        self.initial_recovered = require_non_negative("initial recovered R0", cfg["R0"])
        s0 = cfg["S0"] if cfg["S0"] is not None else (
            self.N - self.E0 - self.I0 - self.initial_recovered)
        self.S0 = to_float("initial susceptible S0", s0)
        check_population(self.N, {"S0": self.S0, "E0": self.E0,
                                  "I0": self.I0, "R0": self.initial_recovered})
        self.days, self.dt = check_time_parameters(cfg["days"], cfg["dt"])

        if self.gamma == 0:
            self.R0_basic = math.inf
        else:
            self.R0_basic = self.beta * self.contact_rate / self.gamma

    def _rhs(self, _time, state):
        S, E, I, _R = state
        infection = self.beta * self.contact_rate * S * I / self.N
        return np.array([-infection,
                         infection - self.sigma * E,
                         self.sigma * E - self.gamma * I,
                         self.gamma * I])

    def run_simulation(self):
        """Return {"time", "S", "E", "I", "R", "R0_basic"}; arrays have days+1 values."""
        traj = rk4_daily(self._rhs,
                         [self.S0, self.E0, self.I0, self.initial_recovered],
                         self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "R0_basic": float(self.R0_basic),
        }
