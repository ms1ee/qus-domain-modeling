"""Susceptible-Infectious (SI) model with contact-rate driven transmission.

    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N

The total population N = S + I is constant.
"""

import time

import numpy as np

from .numerics import (check_closed_population, check_nonnegative,
                       check_positive, check_time_settings, rk4_integrate)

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
    """SI epidemic model integrated with RK4."""

    def __init__(self, config=None):
        user_config = dict(config or {})
        cfg = {**DEFAULT_CONFIG, **user_config}
        if "S0" not in user_config:
            cfg["S0"] = cfg["N"] - cfg["I0"]
        self.N = int(check_positive("N", cfg["N"]))
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.r = check_nonnegative("r", cfg["r"])
        self.S0 = int(check_nonnegative("S0", cfg["S0"]))
        self.I0 = int(check_nonnegative("I0", cfg["I0"]))
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])
        check_closed_population(self.N, [self.S0, self.I0])
        self.last_run_seconds = 0.0

    def _rhs(self, y):
        """Right-hand side of the SI equations."""
        susceptible, infectious = y
        new_infections = self.beta * self.r * susceptible * infectious / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Run the simulation.

        Returns
        -------
        dict
            ``"S"`` and ``"I"`` arrays with one value per day (day 0..days),
            plus ``"time"`` with the day index.
        """
        start = time.perf_counter()
        traj = rk4_integrate(self._rhs, [self.S0, self.I0], self.days, self.dt)
        traj = np.clip(traj, 0.0, None)
        self.last_run_seconds = time.perf_counter() - start
        return {
            "time": np.arange(self.days + 1),
            "S": traj[:, 0],
            "I": traj[:, 1],
        }
