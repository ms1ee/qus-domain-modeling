"""Susceptible-Infectious-Recovered (SIR) model (PRD section 2.1)."""

import numpy as np

from models.integrator import euler_integrate
from validation import (check_nonnegative, check_population, check_positive,
                        check_time_params, merge_config)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


class SIRModel:
    """SIR model with mass-action transmission.

    ``R0`` in the configuration is the initial number of recovered
    individuals; the basic reproduction number is available through
    :meth:`basic_reproduction_number`.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.R0 = check_nonnegative("R0", cfg["R0"])
        if "S0" in cfg:
            self.S0 = check_nonnegative("S0", cfg["S0"])
        else:
            self.S0 = self.N - self.I0 - self.R0
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        check_population(self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0})
        check_time_params(self.days, self.dt)

    def basic_reproduction_number(self):
        """Return R0 = beta / gamma."""
        return float(self.beta / self.gamma)

    def _derivative(self, y):
        """Right-hand side of the SIR system."""
        susceptible, infectious, _ = y
        infection = self.beta * susceptible * infectious / self.N
        recovery = self.gamma * infectious
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict: "time", "S", "I", "R" arrays (one value per day).
        """
        traj = euler_integrate(self._derivative,
                               [self.S0, self.I0, self.R0],
                               self.days, self.dt)
        return {
            "time": np.arange(traj.shape[0], dtype=float),
            "S": traj[:, 0],
            "I": traj[:, 1],
            "R": traj[:, 2],
        }
