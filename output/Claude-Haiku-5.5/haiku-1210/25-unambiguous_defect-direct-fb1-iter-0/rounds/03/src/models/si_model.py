"""Susceptible-Infectious (SI) model.

Mass-action dynamics with effective contact rate ``beta * r``::

    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N

If ``S0`` is not given explicitly it is derived as ``N - I0`` so that a
custom population size works without restating the initial state.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping

import numpy as np

from models.common import integrate_ode, merge_config
from validation import (check_number, check_population,
                        check_positive_int, check_result_consistency)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """SI epidemic model integrated with a fixed-step Runge-Kutta scheme."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        explicit = set(config.keys()) if isinstance(config, Mapping) else set()
        self.N = check_number("N", cfg["N"], minimum=0, strict_min=True)
        self.beta = check_number("beta", cfg["beta"], minimum=0)
        self.r = check_number("r", cfg["r"], minimum=0)
        self.I0 = check_number("I0", cfg["I0"], minimum=0)
        s0 = cfg["S0"] if "S0" in explicit else self.N - self.I0
        self.S0 = check_number("S0", s0, minimum=0)
        self.days = check_positive_int("days", cfg["days"])
        self.dt = check_number("dt", cfg["dt"], minimum=0, strict_min=True)
        check_population(self.N, {"S0": self.S0, "I0": self.I0})

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with arrays "S" and "I" (one value per day, day 0 to
        ``days`` inclusive).
        """
        rate = self.beta * self.r / self.N

        def rhs(y):
            s, i = y[0], y[1]
            new_infections = rate * s * i
            return np.array([-new_infections, new_infections])

        traj = integrate_ode(rhs, [self.S0, self.I0], self.days, self.dt)
        result = {"S": traj[:, 0], "I": traj[:, 1]}
        check_result_consistency(result, compartments=("S", "I"),
                                 total=self.N)
        return result
