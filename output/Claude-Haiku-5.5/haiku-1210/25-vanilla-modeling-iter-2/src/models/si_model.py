"""Susceptible-Infectious (SI) model."""

import numpy as np

from models.common import integrate_daily, merge_config, to_float, to_int, validate_time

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
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = to_int("N", cfg["N"], minimum=1)
        self.beta = to_float("beta", cfg["beta"], minimum=0.0)
        self.r = to_float("r", cfg["r"], minimum=0.0)
        self.S0 = to_int("S0", cfg["S0"], minimum=0)
        self.I0 = to_int("I0", cfg["I0"], minimum=0)
        self.days, self.dt = validate_time(cfg["days"], cfg["dt"])
        if self.S0 + self.I0 != self.N:
            raise ValueError(
                f"abnormal initial conditions: S0 + I0 = {self.S0 + self.I0} "
                f"must equal N = {self.N}")

    def _derivative(self, y):
        """Right-hand side of the SI equations for state y = [S, I]."""
        S, I = y
        infection = self.beta * self.r * S * I / self.N
        return np.array([-infection, infection])

    def run_simulation(self):
        """Simulate from day 0 to ``days``; returns arrays "S" and "I" (one value per day)."""
        traj = integrate_daily(self._derivative, [self.S0, self.I0], self.days, self.dt)
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy()}
