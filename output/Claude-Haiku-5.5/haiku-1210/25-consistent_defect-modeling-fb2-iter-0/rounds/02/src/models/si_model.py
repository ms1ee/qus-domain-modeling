"""Susceptible-Infectious (SI) model.

Equations (Euler integration with step dt):
    dS/dt = -beta * r * S * I / N
    dI/dt = +beta * r * S * I / N
"""

import logging

import numpy as np

from models.common import (check_compartments, merge_config, require_days,
                           require_nonnegative, require_number, require_positive,
                           steps_per_day)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


class SIModel:
    """SI model with daily output over a configurable number of days."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.name = "SI"
        self.N = require_positive("population N", cfg["N"])
        self.beta = require_nonnegative("transmission rate beta", cfg["beta"])
        self.r = require_nonnegative("contact rate r", cfg["r"])
        self.S0 = require_nonnegative("S0", cfg["S0"])
        self.I0 = require_nonnegative("I0", cfg["I0"])
        check_compartments(self.N, {"S0": self.S0, "I0": self.I0})
        self.days = require_days(cfg["days"])
        self.simulationDays = self.days
        self.dt = require_number("time step dt", cfg["dt"])
        self.steps_per_day = steps_per_day(self.dt)

    def run_simulation(self) -> dict:
        """Integrate the SI model.

        Returns a dict with numpy arrays "S" and "I", one value per day
        from day 0 to day ``days`` (inclusive).
        """
        h = 1.0 / self.steps_per_day
        s_val, i_val = self.S0, self.I0
        s_out = np.empty(self.days + 1, dtype=float)
        i_out = np.empty(self.days + 1, dtype=float)
        s_out[0], i_out[0] = s_val, i_val
        for day in range(1, self.days + 1):
            for _ in range(self.steps_per_day):
                new_inf = min(self.beta * self.r * s_val * i_val / self.N * h, s_val)
                s_val -= new_inf
                i_val += new_inf
            s_out[day], i_out[day] = s_val, i_val
        logger.info("SI simulation finished: %d days", self.days)
        return {"S": s_out, "I": i_out}
