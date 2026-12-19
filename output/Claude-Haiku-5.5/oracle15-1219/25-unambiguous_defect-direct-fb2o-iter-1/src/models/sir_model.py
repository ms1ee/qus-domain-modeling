"""Susceptible-Infectious-Recovered (SIR) model."""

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
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999.0,
    "I0": 1.0,
    "R0": 0.0,
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """SIR model: dS = -beta*S*I/N, dI = beta*S*I/N - gamma*I, dR = gamma*I.

    The config key ``R0`` is the initial number of recovered individuals;
    the basic reproduction number is available as
    ``basic_reproduction_number`` (beta / gamma).
    """

    def __init__(self, config=None):
        """Create the model.

        Raises:
            ValueError: for a negative transmission rate, a non-positive
                recovery rate, negative counts, or inconsistent populations.
        """
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.S0 = check_nonnegative("S0", cfg["S0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.R0_init = check_nonnegative("R0", cfg["R0"])
        check_population_sum(
            self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0_init}
        )
        self.days = check_positive_int("days", cfg["days"])
        self.dt = check_positive("dt", cfg["dt"])
        logger.debug("SIR model configured: %s", cfg)

    @property
    def basic_reproduction_number(self):
        """Basic reproduction number R0 = beta / gamma."""
        return float(self.beta / self.gamma)

    def _derivative(self, state):
        """Return the time derivatives of [S, I, R]."""
        susceptible, infected, _ = state
        new_infections = self.beta * susceptible * infected / self.N
        return np.array(
            [-new_infections, new_infections - self.gamma * infected,
             self.gamma * infected]
        )

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with numpy arrays "S", "I", "R" and "time" (day 0 .. days).
        """
        trajectory = integrate_rk4(
            self._derivative,
            [self.S0, self.I0, self.R0_init],
            self.days,
            self.dt,
        )
        return {
            "time": time_axis(self.days),
            "S": trajectory[:, 0],
            "I": trajectory[:, 1],
            "R": trajectory[:, 2],
        }
