"""Susceptible-Infectious-Recovered (SIR) model with parameter validation.

Dynamics:
    dS/dt = -beta * S * I / N
    dI/dt = beta * S * I / N - gamma * I
    dR/dt = gamma * I
The basic reproduction number is R0 = beta / gamma.
"""

import numpy as np

from models.numerics import integrate_rk4
from validation import (
    require_rate,
    validate_initial_conditions,
    validate_population,
    validate_time_parameters,
)

DEFAULT_SIR_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


class SIRModel:
    """SIR model.

    Note: the config key ``R0`` denotes the *initial number of recovered individuals*,
    as required by the interface.  The basic reproduction number is available through
    :meth:`basic_reproduction_number`.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_SIR_CONFIG)
        if config:
            cfg.update(config)
        self.config = cfg
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.gamma = cfg["gamma"]
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.R0 = cfg["R0"]  # initial recovered count
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self._validate()

    def _validate(self):
        """Detect parameter anomalies and raise ValueError with a specific message."""
        self.N = validate_population(self.N)
        self.beta = require_rate("transmission rate beta", self.beta)
        self.gamma = require_rate("recovery rate gamma", self.gamma)
        if self.gamma == 0:
            raise ValueError(
                "recovery rate gamma must be greater than 0: "
                "the basic reproduction number R0 = beta/gamma is undefined when gamma = 0"
            )
        validate_initial_conditions(
            self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0}
        )
        self.days, self.dt = validate_time_parameters(self.days, self.dt)

    def basic_reproduction_number(self):
        """Return R0 = beta / gamma (gamma is validated to be positive)."""
        self._validate()
        return self.beta / self.gamma

    def _derivatives(self, y):
        """Right-hand side of the SIR equations."""
        S, I, R = y
        new_infections = self.beta * S * I / self.N
        return np.array([-new_infections, new_infections - self.gamma * I, self.gamma * I])

    def run_simulation(self):
        """Run the simulation; returns daily arrays for S, I and R (days 0..days)."""
        self._validate()
        y0 = np.array([self.S0, self.I0, self.R0], dtype=float)
        trajectory = integrate_rk4(self._derivatives, y0, self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": trajectory[:, 0],
            "I": trajectory[:, 1],
            "R": trajectory[:, 2],
        }
