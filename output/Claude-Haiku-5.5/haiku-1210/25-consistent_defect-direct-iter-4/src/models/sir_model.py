"""Susceptible-Infectious-Recovered (SIR) model.

Dynamics:
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

Basic reproduction number R0 = beta / gamma. With gamma = 0 there is no
recovery: the model reduces to SI, R0 is infinite and a warning is logged.
"""

import logging
import math

import numpy as np

from .integrator import rk4_daily
from .param_checks import (check_population, check_time_parameters,
                           require_non_negative, require_positive, to_float)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,   # defaults to N - I0 - R0
    "I0": 1,
    "R0": 0,      # initial number of recovered individuals
    "days": 100,
    "dt": 1.0,
}


class SIRModel:
    """SIR model integrated with a fixed-step RK4 scheme."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = require_positive("population N", cfg["N"])
        self.beta = require_non_negative("transmission rate beta", cfg["beta"])
        self.gamma = require_non_negative("recovery rate gamma", cfg["gamma"])
        self.I0 = require_non_negative("initial infected I0", cfg["I0"])
        self.initial_recovered = require_non_negative("initial recovered R0", cfg["R0"])
        s0 = cfg["S0"] if cfg["S0"] is not None else self.N - self.I0 - self.initial_recovered
        self.S0 = to_float("initial susceptible S0", s0)
        check_population(self.N, {"S0": self.S0, "I0": self.I0, "R0": self.initial_recovered})
        self.days, self.dt = check_time_parameters(cfg["days"], cfg["dt"])

        if self.gamma == 0:
            self.basic_reproduction_number = math.inf
            logger.warning("gamma=0: no recovery; the model reduces to SI and R0 is infinite")
        else:
            self.basic_reproduction_number = self.beta / self.gamma

    def _rhs(self, _time, state):
        S, I, _R = state
        new_infections = self.beta * S * I / self.N
        return np.array([-new_infections,
                         new_infections - self.gamma * I,
                         self.gamma * I])

    def run_simulation(self):
        """Return {"time", "S", "I", "R", "R0_basic"}; arrays have days+1 values."""
        traj = rk4_daily(self._rhs, [self.S0, self.I0, self.initial_recovered], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
            "R": traj[:, 2].copy(),
            "R0_basic": self.basic_reproduction_number,
        }
