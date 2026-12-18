"""Susceptible-Infectious-Recovered (SIR) model.

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

The basic reproduction number is R0 = beta / gamma, as specified in the PRD.
"""

import numpy as np

from models.base import merge_config, rk4_integrate
from validation import (
    require_non_negative,
    require_population_split,
    require_positive,
    require_positive_int,
    require_time_step,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """SIR epidemic model integrated with a fixed-step RK4 scheme.

    The config key ``R0`` is the initial number of recovered individuals; the
    basic reproduction number is stored as ``basic_reproduction_number``.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.name = "SIR"
        self.N = require_positive_int("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.initial_infectious = require_non_negative("I0", cfg["I0"])
        self.initial_recovered = require_non_negative("R0", cfg["R0"])
        if cfg.get("S0") is None:
            susceptible = self.N - self.initial_infectious - self.initial_recovered
        else:
            susceptible = cfg["S0"]
        self.initial_susceptible = require_non_negative("S0", susceptible)
        self.days = require_positive_int("days", cfg["days"])
        self.dt = require_time_step("dt", cfg["dt"])
        require_population_split(
            self.N,
            {
                "S0": self.initial_susceptible,
                "I0": self.initial_infectious,
                "R0": self.initial_recovered,
            },
        )
        self.basic_reproduction_number = self.beta / self.gamma

    def _derivative(self, y):
        """Right-hand side of the SIR equations for state ``y = [S, I, R]``."""
        s, i, _ = y
        infection = self.beta * s * i / self.N
        recovery = self.gamma * i
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self):
        """Simulate the model.

        Returns a dict with numpy arrays "time", "S", "I" and "R".
        """
        y0 = [self.initial_susceptible, self.initial_infectious, self.initial_recovered]
        trajectory = rk4_integrate(self._derivative, y0, self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": trajectory[:, 0].copy(),
            "I": trajectory[:, 1].copy(),
            "R": trajectory[:, 2].copy(),
        }
