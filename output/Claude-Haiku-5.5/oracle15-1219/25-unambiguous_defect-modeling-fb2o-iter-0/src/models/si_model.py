"""Susceptible-Infectious (SI) model."""

from __future__ import annotations

import numpy as np

from .numerics import (check_days, check_number, check_total, merge_config,
                       rk4_integrate)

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
    """SI model with mass-action contacts.

    dS/dt = -beta*r*S*I/N,   dI/dt = beta*r*S*I/N

    ``beta`` is the transmission probability per contact and ``r`` the
    contact rate per day.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_number("N", cfg["N"], 0.0, strict=True)
        self.beta = check_number("beta", cfg["beta"], 0.0)
        self.r = check_number("r", cfg["r"], 0.0)
        self.S0 = check_number("S0", cfg["S0"], 0.0)
        self.I0 = check_number("I0", cfg["I0"], 0.0)
        self.days = check_days(cfg["days"])
        self.dt = check_number("dt", cfg["dt"], 0.0, strict=True)
        check_total(self.N, {"S0": self.S0, "I0": self.I0})

    def _derivatives(self, state: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI equations."""
        s, i = state
        new_infections = self.beta * self.r * s * i / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> dict:
        """Simulate the model.

        Returns:
            dict with keys "S" and "I", numpy arrays with one value per day
            from day 0 to day ``days``.
        """
        states = rk4_integrate(self._derivatives, [self.S0, self.I0],
                               self.days, self.dt)
        return {"S": states[:, 0], "I": states[:, 1]}
