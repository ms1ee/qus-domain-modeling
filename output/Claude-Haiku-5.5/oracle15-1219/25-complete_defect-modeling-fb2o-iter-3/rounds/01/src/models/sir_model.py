"""Susceptible-Infectious-Recovered (SIR) epidemic model.

Equations::

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

The basic reproduction number is defined as R0 = beta / gamma.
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
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


class SIRModel(EpidemicModel):
    """SIR model. The config key ``R0`` is the initial recovered count."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        population = require_number("N", cfg["N"], positive=True)
        days = require_number("days", cfg["days"], positive=True)
        self.beta = require_number("beta", cfg["beta"], nonnegative=True)
        self.gamma = require_number("gamma", cfg["gamma"], positive=True)
        self.S0 = require_number("S0", cfg["S0"], nonnegative=True)
        self.I0 = require_number("I0", cfg["I0"], nonnegative=True)
        self.initial_recovered = require_number("R0", cfg["R0"], nonnegative=True)
        self.dt = require_number("dt", cfg["dt"], positive=True)
        check_initial_compartments(
            population,
            {"S0": self.S0, "I0": self.I0, "R0": self.initial_recovered},
        )
        super().__init__("SIR", population, days)
        self.N = float(self.total_population)
        self.basic_reproduction_number = self.beta / self.gamma
        self.time = np.arange(self.simulation_days + 1, dtype=float)

    def _rhs(self, t, y):
        """Right-hand side of the SIR equations."""
        s = max(y[0], 0.0)
        i = max(y[1], 0.0)
        infection = self.beta * s * i / self.N
        recovery = self.gamma * i
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self):
        """Integrate the model.

        Returns
        -------
        dict
            ``"S"``, ``"I"``, ``"R"``: arrays with one value per day.
        """
        trajectory = rk4_integrate(
            self._rhs,
            [self.S0, self.I0, self.initial_recovered],
            self.simulation_days,
            self.dt,
        )
        self.time = np.arange(trajectory.shape[0], dtype=float)
        return {
            "S": trajectory[:, 0],
            "I": trajectory[:, 1],
            "R": trajectory[:, 2],
        }
