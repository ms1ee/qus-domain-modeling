"""SI (Susceptible-Infectious) epidemic model.

Equations (per day):
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

import logging

import numpy as np

from models.numerics import rk4_integrate
from models.validation import (
    check_initial_conditions,
    check_population,
    check_result_consistency,
    check_time_parameters,
    require_nonnegative,
)

logger = logging.getLogger(__name__)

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
    """Deterministic SI model integrated with a fourth-order Runge-Kutta scheme."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        self.N = check_population(cfg["N"])
        self.beta = require_nonnegative("transmission rate beta", cfg["beta"])
        self.r = require_nonnegative("contact rate r", cfg["r"])
        self.S0 = require_nonnegative("initial susceptible count S0", cfg["S0"])
        self.I0 = require_nonnegative("initial infectious count I0", cfg["I0"])
        check_initial_conditions(self.N, {"S0": self.S0, "I0": self.I0})
        self.days, self.dt = check_time_parameters(cfg["days"], cfg["dt"])

    def _derivative(self, t, y):
        """Right-hand side of the SI equations."""
        S, I = y
        new_infections = self.beta * self.r * S * I / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Run the simulation.

        Returns
        -------
        dict
            "time": day indices 0..days; "S", "I": daily values as numpy arrays.
        """
        traj = rk4_integrate(self._derivative, [self.S0, self.I0], self.days, self.dt)
        result = {
            "time": np.arange(self.days + 1),
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
        }
        for issue in check_result_consistency(result, self.N, ["S", "I"]):
            logger.warning("SI result consistency: %s", issue)
        return result
