"""Susceptible-Infectious (SI) model."""

import numpy as np

from config import DEFAULT_PARAMS, merge_config
from models._integrator import rk4_integrate
from validation import ParameterValidator


class SIModel:
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N.

    Configuration keys: N, beta, r, S0, I0, days, dt.
    """

    MODEL_TYPE = "SI"

    def __init__(self, config=None):
        self.config = merge_config(DEFAULT_PARAMS["SI"], config)
        ParameterValidator("SI_rules").validate(self.config, self.MODEL_TYPE)
        c = self.config
        self.N = int(c["N"])
        self.beta = float(c["beta"])
        self.r = float(c["r"])
        self.S0 = int(c["S0"])
        self.I0 = int(c["I0"])
        self.days = int(c["days"])
        self.dt = float(c["dt"])

    @property
    def contact_coefficient(self):
        """Effective transmission coefficient beta * r."""
        return self.beta * self.r

    def _derivatives(self, y):
        S, I = y
        infection = self.beta * self.r * S * I / self.N
        return np.array([-infection, infection])

    def run_simulation(self):
        """Integrate the model.

        Returns a dict with "time", "S", "I" arrays of length days + 1.
        """
        states = rk4_integrate(self._derivatives, [self.S0, self.I0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": states[:, 0],
            "I": states[:, 1],
        }
