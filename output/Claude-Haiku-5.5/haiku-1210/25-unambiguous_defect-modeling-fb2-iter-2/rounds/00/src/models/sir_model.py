"""Classic SIR (Susceptible-Infectious-Recovered) epidemic model."""

import numpy as np

from models.numerics import integrate_daily, merge_config, require_days, require_number

DEFAULT_CONFIG = {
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
    """SIR model with mass-action incidence beta * S * I / N.

    Note: ``R0`` in the configuration is the initial number of recovered
    individuals. The basic reproduction number is available through the
    ``basic_reproduction_number`` property (beta / gamma).
    """

    def __init__(self, config=None):
        self.config = merge_config(DEFAULT_CONFIG, config)
        for key, value in self.config.items():
            setattr(self, key, value)

    @property
    def basic_reproduction_number(self):
        """Basic reproduction number R0 = beta / gamma.

        Returns infinity when gamma is zero and NaN for non-numeric values.
        """
        try:
            beta = float(self.beta)
            gamma = float(self.gamma)
        except (TypeError, ValueError):
            return float("nan")
        if gamma <= 0:
            return float("inf")
        return beta / gamma

    def validate(self):
        """Check parameter validity.

        Raises:
            ValueError: for negative transmission rate, non-positive recovery
                rate, invalid population or initial conditions.
        """
        self.N = require_number("N", self.N, 0, strict_min=True)
        self.beta = require_number("beta (transmission rate)", self.beta, 0)
        self.gamma = require_number("gamma (recovery rate)", self.gamma, 0, strict_min=True)
        self.S0 = require_number("S0", self.S0, 0)
        self.I0 = require_number("I0", self.I0, 0)
        self.R0 = require_number("R0 (initial recovered)", self.R0, 0)
        if self.S0 + self.I0 + self.R0 > self.N:
            raise ValueError("S0 + I0 + R0 must not exceed N")
        self.days = require_days(self.days)
        self.dt = require_number("dt", self.dt, 0, strict_min=True)

    def run_simulation(self):
        """Integrate the model.

        Returns:
            dict with keys "S", "I", "R": numpy arrays, one value per day
            from day 0 to day ``days``.

        Raises:
            ValueError: if the parameters are invalid.
        """
        self.validate()
        N, beta, gamma = self.N, self.beta, self.gamma

        def rhs(y):
            S, I, R = y
            new_infections = beta * S * I / N
            return np.array([-new_infections, new_infections - gamma * I, gamma * I])

        trajectory = integrate_daily(rhs, [self.S0, self.I0, self.R0], self.days, self.dt)
        return {
            "S": trajectory[:, 0].copy(),
            "I": trajectory[:, 1].copy(),
            "R": trajectory[:, 2].copy(),
        }
