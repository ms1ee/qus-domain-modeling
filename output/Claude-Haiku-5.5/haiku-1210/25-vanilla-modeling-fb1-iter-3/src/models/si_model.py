"""Susceptible-Infectious (SI) model.

Dynamics (per day):
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

import numpy as np

from models.base import (
    nonnegative_issues,
    population_issues,
    raise_if_invalid,
    rk4_integrate,
    time_parameter_issues,
)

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
    """SI model with transmission term beta * r * S * I / N."""

    def __init__(self, config=None):
        self.config = dict(DEFAULT_CONFIG)
        self.config.update(config or {})
        self.N = self.config["N"]
        self.beta = self.config["beta"]
        self.r = self.config["r"]
        self.S0 = self.config["S0"]
        self.I0 = self.config["I0"]
        self.days = self.config["days"]
        self.dt = self.config["dt"]
        raise_if_invalid(self.validate(), "SI")

    def validate(self):
        """Return the list of (issue_type, message) found in the parameters."""
        issues = population_issues(self.N, {"S0": self.S0, "I0": self.I0})
        issues += time_parameter_issues(self.days, self.dt)
        issues += nonnegative_issues({"beta": self.beta, "r": self.r})
        return issues

    def run_simulation(self):
        """Integrate the SI model.

        Returns
        -------
        dict
            "S" and "I" numpy arrays with one value per day from day 0 to ``days``.
        """
        raise_if_invalid(self.validate(), "SI")
        population = float(self.N)
        rate = float(self.beta) * float(self.r)

        def deriv(y):
            s_val, i_val = y
            flow = rate * s_val * i_val / population
            return np.array([-flow, flow])

        traj = rk4_integrate(deriv, [self.S0, self.I0], int(self.days), float(self.dt))
        return {"S": traj[:, 0], "I": traj[:, 1]}
