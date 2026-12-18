"""Susceptible-Infectious (SI) model.

Equations (mass-action contact model with contact rate r):

    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

from __future__ import annotations

import numpy as np

from models.ode_utils import rk4_integrate
from validation import (check_compartments, check_days, check_dt,
                        check_nonnegative, check_positive, merge_config)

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
    """Susceptible-Infectious model integrated with an RK4 scheme."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.r = check_nonnegative("r", cfg["r"])
        self.S0 = check_nonnegative("S0", cfg["S0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        check_compartments(self.N, S=self.S0, I=self.I0)
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI equations."""
        s, i = y
        new_infections = self.beta * self.r * s * i / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns a dict with ``time`` (days 0..days), ``S`` and ``I`` arrays.
        """
        traj = rk4_integrate(self._rhs, [self.S0, self.I0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": traj[:, 0],
            "I": traj[:, 1],
        }
