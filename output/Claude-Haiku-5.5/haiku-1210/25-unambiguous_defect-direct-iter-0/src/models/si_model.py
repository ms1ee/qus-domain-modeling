"""Susceptible-Infectious (SI) model with a mass-action contact term.

Equations (continuous time, integrated with RK4)::

    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

import numpy as np

from models.integrators import rk4_integrate
from validation import require_nonnegative, require_positive, require_sum_equal

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


class SIModel:
    """SI model: susceptible individuals become infectious and never recover."""

    def __init__(self, config=None):
        self.config = dict(DEFAULT_CONFIG)
        self.config.update(config or {})
        for key, value in self.config.items():
            setattr(self, key, value)
        self._validate()
        self.result = None

    def _validate(self):
        """Raise ``ValueError`` for invalid parameters or initial states."""
        require_positive("N", self.N)
        require_nonnegative("beta", self.beta)
        require_nonnegative("r", self.r)
        require_nonnegative("S0", self.S0)
        require_nonnegative("I0", self.I0)
        require_sum_equal("N", self.N, {"S0": self.S0, "I0": self.I0})
        require_positive("days", self.days)
        require_positive("dt", self.dt)

    def run_simulation(self):
        """Integrate the model and return ``{"S": array, "I": array}``.

        Each array has ``days + 1`` values, one per day from day 0 to day ``days``.
        """
        self._validate()
        population = float(self.N)
        beta = float(self.beta)
        contact = float(self.r)

        def rhs(y):
            s_comp, i_comp = y
            new_infections = beta * contact * s_comp * i_comp / population
            return np.array([-new_infections, new_infections])

        traj = rk4_integrate(rhs, [self.S0, self.I0], self.days, self.dt)
        self.result = {"S": traj[:, 0], "I": traj[:, 1]}
        return self.result
