"""Susceptible-Infectious-Recovered (SIR) model.

Equations:
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
Basic reproduction number: R0 = beta / gamma.
"""
from __future__ import annotations

import numpy as np

from models.numerics import integrate_daily
from models.validation import (
    check_initial_conditions,
    check_population,
    check_rate,
    check_time,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """SIR model. ``R0`` in the config is the initial recovered count.

    The attribute ``basic_reproduction_number`` holds beta/gamma.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.gamma = cfg["gamma"]
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.R_init = cfg["R0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self.basic_reproduction_number = None
        self.validate_parameters()

    def validate_parameters(self):
        """Detect parameter anomalies and raise ValueError with a clear message.

        Checked anomalies: negative or non-finite values, out-of-range rates,
        gamma = 0 (R0 undefined), inconsistent initial conditions, invalid
        population and invalid time parameters.
        """
        self.N = check_population(self.N)
        self.beta = check_rate("transmission rate beta", self.beta)
        self.gamma = check_rate("recovery rate gamma", self.gamma)
        if self.gamma == 0:
            raise ValueError(
                "recovery rate gamma must be greater than 0: the basic reproduction "
                "number R0 = beta/gamma is undefined when gamma = 0"
            )
        initial = check_initial_conditions(
            self.N,
            {"S0": self.S0, "I0": self.I0, "R0": self.R_init},
            require_total=True,
        )
        self.S0 = initial["S0"]
        self.I0 = initial["I0"]
        self.R_init = initial["R0"]
        self.days, self.dt = check_time(self.days, self.dt)
        self.basic_reproduction_number = self.beta / self.gamma
        return True

    def run_simulation(self) -> dict:
        """Integrate the SIR equations.

        Returns:
            Dict with keys "S", "I", "R" (numpy arrays, days 0..days).
        """
        self.validate_parameters()
        beta, gamma, population = self.beta, self.gamma, self.N

        def rhs(_t, y):
            s, i, _r = y
            infection = beta * s * i / population
            recovery = gamma * i
            return np.array([-infection, infection - recovery, recovery])

        out = integrate_daily(
            rhs, [self.S0, self.I0, self.R_init], self.days, self.dt
        )
        return {"S": out[:, 0], "I": out[:, 1], "R": out[:, 2]}
