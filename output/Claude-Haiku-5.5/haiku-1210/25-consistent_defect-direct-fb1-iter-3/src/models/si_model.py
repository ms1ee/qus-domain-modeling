"""Susceptible-Infectious (SI) epidemic model.

Equations (N = S + I is constant):
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

import numpy as np

from numerics import integrate_rk4
from validation import (
    check_population,
    check_rate,
    check_time,
    is_finite_number,
    raise_on_errors,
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
    """SI model returning daily susceptible and infectious counts."""

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user)
        # If only N is supplied, derive S0 = N - I0 so the configuration is consistent.
        if "S0" not in user and all(is_finite_number(cfg[k]) for k in ("N", "I0")):
            cfg["S0"] = cfg["N"] - cfg["I0"]
        self.config = cfg
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.r = cfg["r"]
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self.validate_parameters()

    def validate_parameters(self):
        """Raise ValueError describing every invalid parameter."""
        errors = []
        errors += check_population(self.N, {"S0": self.S0, "I0": self.I0})
        errors += check_rate("transmission rate beta", self.beta)
        errors += check_rate("contact rate r", self.r)
        errors += check_time(self.days, self.dt)
        raise_on_errors("SI", errors)

    def run_simulation(self):
        """Integrate the model and return {"S": array, "I": array}.

        Each array has days + 1 values (day 0 .. day `days`).
        """
        self.validate_parameters()

        def derivative(y):
            s, i = y
            new_infections = self.beta * self.r * s * i / self.N
            return np.array([-new_infections, new_infections])

        traj = integrate_rk4(derivative, [self.S0, self.I0], self.days, self.dt)
        return {"S": traj[:, 0], "I": traj[:, 1]}
