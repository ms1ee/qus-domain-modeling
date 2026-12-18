"""Susceptible-Infectious (SI) model: closed population without recovery.

    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

import numpy as np

from models.integrator import rk4_integrate
from models.validation import (
    check_initial_conditions,
    check_non_negative,
    check_population,
    check_time_parameters,
    to_finite_float,
)

_DEFAULTS = {"N": 10000, "beta": 0.01, "r": 10, "I0": 1, "days": 200, "dt": 1.0}


class SIModel:
    """Deterministic SI model integrated with a fixed-step RK4 scheme."""

    def __init__(self, config=None):
        cfg = {**_DEFAULTS, **(config or {})}
        self.N = check_population(cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.r = check_non_negative("r", cfg["r"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        if cfg.get("S0") is None:
            self.S0 = self.N - self.I0
        else:
            self.S0 = to_finite_float("S0", cfg["S0"])
        check_initial_conditions(self.N, {"S0": self.S0, "I0": self.I0})
        self.days, self.dt = check_time_parameters(cfg["days"], cfg["dt"])

    def _rhs(self, y):
        """Right-hand side of the SI equations."""
        S, I = y
        new_infections = self.beta * self.r * S * I / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Run the simulation.

        Returns
        -------
        dict
            "time", "S", "I": numpy arrays with one value per day (day 0..days).
        """
        traj = rk4_integrate(self._rhs, [self.S0, self.I0], self.days, self.dt)
        return {"time": np.arange(self.days + 1), "S": traj[:, 0], "I": traj[:, 1]}
