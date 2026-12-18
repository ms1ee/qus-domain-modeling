"""Susceptible-Infectious (SI) epidemic model (PRD Section 2.1)."""

import numpy as np

from models.integrator import integrate
from validation import require_days, require_range, require_time_step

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
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N.

    The effective contact coefficient is beta * r (transmission probability per contact
    times the number of contacts per day).
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        self.N = require_range("N", cfg["N"], low=1)
        self.beta = require_range("beta", cfg["beta"], low=0)
        self.r = require_range("r", cfg["r"], low=0)
        self.S0 = require_range("S0", cfg["S0"], low=0)
        self.I0 = require_range("I0", cfg["I0"], low=0)
        if self.S0 + self.I0 > self.N * (1 + 1e-9):
            raise ValueError(f"S0 + I0 = {self.S0 + self.I0} exceeds N = {self.N}")
        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])

    def _rhs(self, t, y):
        """Right-hand side of the SI system."""
        s_val, i_val = y
        new_infections = self.beta * self.r * s_val * i_val / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with numpy arrays "S" and "I" holding one value per day, day 0..days.
        """
        traj = integrate(self._rhs, [self.S0, self.I0], self.days, self.dt)
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy()}
