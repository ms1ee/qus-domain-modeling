"""SI (Susceptible-Infectious) epidemic model."""
import numpy as np

from config import SI_DEFAULTS
from models.common import (check_nonnegative, check_population, check_time_parameters,
                           initial_sum_issue, integrate_rk4, merge_config)


class SIModel:
    """Deterministic SI model with effective transmission rate beta * r.

    dS/dt = -beta*r*S*I/N,  dI/dt = beta*r*S*I/N
    """

    def __init__(self, config=None):
        self.config = merge_config(SI_DEFAULTS, config)
        c = self.config
        self.N = check_population(c["N"])
        self.beta = check_nonnegative("beta", c["beta"])
        self.r = check_nonnegative("r", c["r"])
        self.S0 = check_nonnegative("S0", c["S0"])
        self.I0 = check_nonnegative("I0", c["I0"])
        self.days, _ = check_time_parameters(c["days"], c["dt"])
        self.dt = float(c["dt"])
        issue = initial_sum_issue(self.N, {"S0": self.S0, "I0": self.I0})
        if issue:
            raise ValueError(issue)

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with arrays "S" and "I" holding one value per day (day 0..days).
        """
        k = self.beta * self.r
        N = self.N

        def deriv(y):
            S, I = y
            infection = k * S * I / N
            return np.array([-infection, infection])

        traj = integrate_rk4(deriv, [self.S0, self.I0], self.days, self.dt)
        return {"S": traj[:, 0], "I": traj[:, 1]}
