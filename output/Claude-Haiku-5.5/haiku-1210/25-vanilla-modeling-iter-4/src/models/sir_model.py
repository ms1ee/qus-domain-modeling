"""Susceptible-Infectious-Recovered (SIR) model with parameter validation and edge-case handling."""

import numpy as np

from models.base_model import Model, default_susceptible, merge_config, rk4_integrate
from models.validation import (
    check_initial_conditions,
    check_population,
    check_rate,
    check_time_parameters,
    raise_on_errors,
)


class SIRModel(Model):
    """SIR model: dS/dt = -beta*S*I/N, dI/dt = beta*S*I/N - gamma*I, dR/dt = gamma*I.

    The config key ``R0`` denotes the initial number of recovered individuals.
    The basic reproduction number R0 = beta/gamma is stored as
    ``basic_reproduction_number``.
    """

    DEFAULT_CONFIG = {
        "N": 10000,
        "beta": 0.05,
        "gamma": 0.1,
        "S0": None,
        "I0": 1,
        "R0": 0,
        "days": 100,
        "dt": 1.0,
    }

    def __init__(self, config=None):
        cfg = merge_config(self.DEFAULT_CONFIG, config)
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.gamma = cfg["gamma"]
        self.I0 = cfg["I0"]
        self.R0 = cfg["R0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        if cfg["S0"] is not None:
            self.S0 = cfg["S0"]
        else:
            self.S0 = default_susceptible(self.N, self.I0, self.R0)
        super().__init__("SIR", self.N, self.days, self.dt)
        self.validate_parameters()
        # Safe to divide: gamma > 0 has been verified above.
        self.basic_reproduction_number = self.beta / self.gamma

    def validate_parameters(self):
        """Detect parameter anomalies and raise ValueError with specific messages.

        Detected anomaly types: abnormal population, incorrect time parameters,
        negative or non-numeric rates, zero recovery rate (division by zero in R0),
        and abnormal initial conditions (negative or not summing to N).
        """
        errors = []
        errors += check_population(self.N)
        errors += check_time_parameters(self.days, self.dt)
        errors += check_rate("beta", self.beta)
        errors += check_rate(
            "gamma",
            self.gamma,
            positive=True,
            hint="basic reproduction number R0 = beta/gamma would divide by zero",
        )
        errors += check_initial_conditions(self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0})
        raise_on_errors(errors)

    def _derivatives(self, y):
        """Right-hand side of the SIR equations."""
        s, i, _ = y
        new_infections = self.beta * s * i / self.N
        recoveries = self.gamma * i
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self):
        """Simulate the model and return daily S, I and R arrays (days 0..days)."""
        self.validate_parameters()
        traj = rk4_integrate(self._derivatives, [self.S0, self.I0, self.R0], self.days, self.dt)
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy(), "R": traj[:, 2].copy()}
