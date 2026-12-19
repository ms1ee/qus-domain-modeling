"""Susceptible-Infectious (SI) model."""

import logging

import numpy as np

from models._common import integrate_rk4, time_axis
from validation import (
    check_nonnegative,
    check_population_sum,
    check_positive,
    check_positive_int,
)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999.0,
    "I0": 1.0,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """SI model with transmission term beta * r * S * I / N."""

    def __init__(self, config=None):
        """Create the model, filling missing keys from DEFAULT_CONFIG.

        Raises:
            ValueError: if any parameter is invalid or S0 + I0 != N.
        """
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.r = check_nonnegative("r", cfg["r"])
        self.S0 = check_nonnegative("S0", cfg["S0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        check_population_sum(self.N, {"S0": self.S0, "I0": self.I0})
        self.days = check_positive_int("days", cfg["days"])
        self.dt = check_positive("dt", cfg["dt"])
        logger.debug("SI model configured: %s", cfg)

    def _derivative(self, state):
        """Return dS/dt and dI/dt for the state vector [S, I]."""
        susceptible, infected = state
        new_infections = self.beta * self.r * susceptible * infected / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with numpy arrays "S", "I" and "time" (day 0 .. days).
        """
        trajectory = integrate_rk4(
            self._derivative, [self.S0, self.I0], self.days, self.dt
        )
        return {
            "time": time_axis(self.days),
            "S": trajectory[:, 0],
            "I": trajectory[:, 1],
        }
