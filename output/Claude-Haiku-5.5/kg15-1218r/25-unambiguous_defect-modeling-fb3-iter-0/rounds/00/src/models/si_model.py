"""Susceptible-Infectious (SI) model.

Equations (contact-based mass action):
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

import numpy as np

from models._numerics import (
    check_number,
    check_positive_int,
    check_time_step,
    integrate_rk4,
    merge_config,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


class SIModel:
    """SI epidemic model simulated with an RK4 integrator."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        self.N = check_positive_int("N", cfg["N"])
        self.beta = check_number("beta", cfg["beta"], minimum=0.0)
        self.r = check_number("r", cfg["r"], minimum=0.0)
        self.S0 = check_number("S0", cfg["S0"], minimum=0.0)
        self.I0 = check_number("I0", cfg["I0"], minimum=0.0)
        if self.S0 + self.I0 > self.N + 1e-9:
            raise ValueError("S0 + I0 must not exceed N")
        self.days = check_positive_int("days", cfg["days"])
        self.dt = check_time_step(cfg["dt"])

    def _rhs(self, y):
        """Right-hand side of the SI system for state y = [S, I]."""
        s, i = y
        new_infections = self.beta * self.r * s * i / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with keys "S" and "I": numpy arrays with one value per
        day from day 0 to day ``days`` (inclusive).
        """
        traj = integrate_rk4(self._rhs, [self.S0, self.I0], self.days, self.dt)
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy()}
