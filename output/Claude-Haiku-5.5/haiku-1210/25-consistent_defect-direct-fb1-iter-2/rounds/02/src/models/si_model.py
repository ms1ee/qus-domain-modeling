"""Susceptible-Infectious (SI) model with a daily-sampled RK4 solver."""

import numpy as np

from config import SI_CONFIG
from models.base import (
    check_initial_conditions,
    check_nonnegative,
    check_population,
    check_rate,
    check_time_parameters,
    integrate_rk4,
    merge_config,
)


class SIModel:
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N.

    ``beta`` is the per-contact transmission probability and ``r`` the contact rate.
    """

    def __init__(self, config=None):
        cfg = merge_config(SI_CONFIG, config)
        self.N = check_population(cfg["N"])
        self.beta = check_rate("beta", cfg["beta"])
        self.r = check_rate("r", cfg["r"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        s0 = cfg["S0"] if cfg["S0"] is not None else self.N - self.I0
        self.S0 = check_nonnegative("S0", s0)
        check_initial_conditions(self.N, {"S0": self.S0, "I0": self.I0})
        self.days, self.dt = check_time_parameters(cfg["days"], cfg["dt"])

    def _rhs(self, y):
        """Right-hand side of the SI ODE system."""
        susceptible, infected = y
        new_infections = self.beta * self.r * susceptible * infected / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Run the simulation and return daily arrays for S, I and time."""
        traj = integrate_rk4(self._rhs, [self.S0, self.I0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": traj[:, 0],
            "I": traj[:, 1],
        }
