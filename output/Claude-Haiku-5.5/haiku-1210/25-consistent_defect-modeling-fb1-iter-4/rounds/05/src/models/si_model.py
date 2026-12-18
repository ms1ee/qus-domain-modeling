"""Susceptible-Infectious (SI) model.

Equations (frequency-dependent contact with rate r):
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

import numpy as np

from config import SI_PARAMS
from models.numerics import merge_config, rk4_integrate
from models.validation import ParameterValidator


class SIModel:
    """Deterministic SI epidemic model."""

    def __init__(self, config=None):
        cfg = merge_config(SI_PARAMS, config, s0_others=("I0",))
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.r = cfg["r"]
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self.validate()

    def validate(self):
        """Check parameters; raise ValueError on any anomaly."""
        validator = ParameterValidator()
        validator.check_population(self.N)
        validator.check_non_negative("beta", self.beta)
        validator.check_non_negative("r", self.r)
        validator.check_initial_conditions(self.N, S0=self.S0, I0=self.I0)
        validator.check_time(self.days, self.dt)
        validator.raise_if_invalid()

    def run_simulation(self):
        """Integrate the SI system.

        Returns
        -------
        dict
            "S" and "I": numpy arrays with one value per day (day 0 .. days).
        """
        self.validate()
        N = float(self.N)
        rate = float(self.beta) * float(self.r)

        def deriv(y):
            S, I = y
            new_infections = rate * S * I / N
            return np.array([-new_infections, new_infections])

        traj = rk4_integrate(deriv, [self.S0, self.I0], self.days, self.dt)
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy()}
