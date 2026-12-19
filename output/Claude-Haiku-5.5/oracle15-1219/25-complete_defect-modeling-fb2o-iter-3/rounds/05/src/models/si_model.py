"""Susceptible-Infectious (SI) epidemic model.

Equations::

    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

import numpy as np

from models.base import (
    EpidemicModel,
    check_initial_compartments,
    merge_config,
    require_number,
    rk4_integrate,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel(EpidemicModel):
    """SI model with transmission rate beta and contact rate r."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        population = require_number("N", cfg["N"], positive=True)
        days = require_number("days", cfg["days"], positive=True)
        self.beta = require_number("beta", cfg["beta"], nonnegative=True)
        self.r = require_number("r", cfg["r"], nonnegative=True)
        self.S0 = require_number("S0", cfg["S0"], nonnegative=True)
        self.I0 = require_number("I0", cfg["I0"], nonnegative=True)
        self.dt = require_number("dt", cfg["dt"], positive=True)
        check_initial_compartments(population, {"S0": self.S0, "I0": self.I0})
        super().__init__("SI", population, days)
        self.N = float(self.total_population)
        self.time = np.arange(self.simulation_days + 1, dtype=float)

    def _rhs(self, t, y):
        """Right-hand side of the SI equations."""
        s = max(y[0], 0.0)
        i = max(y[1], 0.0)
        infection = self.beta * self.r * s * i / self.N
        return np.array([-infection, infection])

    def run_simulation(self):
        """Integrate the model.

        Returns
        -------
        dict
            ``"S"`` and ``"I"``: arrays with one value per day (day 0..days).
        """
        trajectory = rk4_integrate(
            self._rhs, [self.S0, self.I0], self.simulation_days, self.dt
        )
        self.time = np.arange(trajectory.shape[0], dtype=float)
        return {"S": trajectory[:, 0], "I": trajectory[:, 1]}
