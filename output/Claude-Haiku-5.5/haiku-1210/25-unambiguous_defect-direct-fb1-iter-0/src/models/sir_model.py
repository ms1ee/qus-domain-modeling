"""Susceptible-Infectious-Recovered (SIR) model.

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

If ``S0`` is not given explicitly it is derived as ``N - I0 - R0``.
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
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,       # initial number of recovered individuals
    "days": 100,
    "dt": 1.0,
}


class SIRModel:
    """SIR epidemic model.

    The attribute ``R0`` holds the *initial recovered count* (as in the
    configuration); the basic reproduction number is returned by
    :meth:`basic_reproduction_number`.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        explicit = set(config.keys()) if isinstance(config, Mapping) else set()
        self.N = check_number("N", cfg["N"], minimum=0, strict_min=True)
        self.beta = check_number("beta", cfg["beta"], minimum=0)
        self.gamma = check_number("gamma", cfg["gamma"], minimum=0)
        if self.gamma <= 0:
            raise ValueError(
                "gamma must be greater than 0: the basic reproduction number "
                "R0 = beta/gamma is undefined for a zero recovery rate")
        self.I0 = check_number("I0", cfg["I0"], minimum=0)
        self.R0 = check_number("R0", cfg["R0"], minimum=0)
        s0 = (cfg["S0"] if "S0" in explicit
              else self.N - self.I0 - self.R0)
        self.S0 = check_number("S0", s0, minimum=0)
        self.days = check_positive_int("days", cfg["days"])
        self.dt = check_number("dt", cfg["dt"], minimum=0, strict_min=True)
        check_population(self.N, {"S0": self.S0, "I0": self.I0,
                                  "R0": self.R0})

    def basic_reproduction_number(self):
        """Return the basic reproduction number beta / gamma."""
        return self.beta / self.gamma

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with arrays "S", "I", "R" (one value per day).
        """
        beta, gamma, n_total = self.beta, self.gamma, self.N

        def rhs(y):
            s, i = y[0], y[1]
            new_infections = beta * s * i / n_total
            return np.array([-new_infections,
                             new_infections - gamma * i,
                             gamma * i])

        traj = integrate_ode(rhs, [self.S0, self.I0, self.R0], self.days,
                             self.dt)
        result = {"S": traj[:, 0], "I": traj[:, 1], "R": traj[:, 2]}
        check_result_consistency(result, compartments=("S", "I", "R"),
                                 total=self.N)
        return result
