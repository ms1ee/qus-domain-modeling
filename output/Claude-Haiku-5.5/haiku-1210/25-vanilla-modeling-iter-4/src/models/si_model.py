"""Susceptible-Infectious (SI) model driven by contact rate and transmission rate."""

import numpy as np

from models.base_model import Model, merge_config, rk4_integrate
from models.validation import (
    check_initial_conditions,
    check_population,
    check_rate,
    check_time_parameters,
    raise_on_errors,
)


class SIModel(Model):
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N."""

    DEFAULT_CONFIG = {
        "N": 10000,
        "beta": 0.01,
        "r": 10.0,
        "S0": 9999,
        "I0": 1,
        "days": 200,
        "dt": 1.0,
    }

    def __init__(self, config=None):
        cfg = merge_config(self.DEFAULT_CONFIG, config)
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.r = cfg["r"]
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        super().__init__("SI", self.N, self.days, self.dt)
        self.validate_parameters()

    def validate_parameters(self):
        """Raise ValueError describing every invalid parameter."""
        errors = []
        errors += check_population(self.N)
        errors += check_time_parameters(self.days, self.dt)
        errors += check_rate("beta", self.beta)
        errors += check_rate("r", self.r)
        errors += check_initial_conditions(self.N, {"S0": self.S0, "I0": self.I0})
        raise_on_errors(errors)

    def _derivatives(self, y):
        """Right-hand side of the SI equations."""
        s, i = y
        new_infections = self.beta * self.r * s * i / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Simulate the model and return daily S and I arrays (days 0..days)."""
        self.validate_parameters()
        traj = rk4_integrate(self._derivatives, [self.S0, self.I0], self.days, self.dt)
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy()}
