"""Susceptible-Infectious (SI) model (PRD section 2.1)."""

import numpy as np

from models.integrator import euler_integrate
from validation import (check_nonnegative, check_population, check_positive,
                        check_time_params, merge_config)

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
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.r = check_nonnegative("r", cfg["r"])
        self.S0 = check_nonnegative("S0", cfg["S0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        check_population(self.N, {"S0": self.S0, "I0": self.I0})
        check_time_params(self.days, self.dt)

    def _derivative(self, y):
        """Right-hand side of the SI system."""
        susceptible, infectious = y
        flow = self.beta * self.r * susceptible * infectious / self.N
        return np.array([-flow, flow])

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict: "time" (days), "S" and "I" arrays with one value per day
            from day 0 to day ``days``.
        """
        traj = euler_integrate(self._derivative, [self.S0, self.I0],
                               self.days, self.dt)
        return {
            "time": np.arange(traj.shape[0], dtype=float),
            "S": traj[:, 0],
            "I": traj[:, 1],
        }
