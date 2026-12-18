"""Susceptible-Infectious-Recovered (SIR) epidemic model.

Equations:
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
The basic reproduction number is R0 = beta / gamma. With gamma = 0 the
recovery term vanishes and the model reduces to the SI model.
"""

import logging
import math

import numpy as np

from numerics import integrate_rk4
from validation import (
    check_population,
    check_rate,
    check_time,
    is_finite_number,
    raise_on_errors,
)

logger = logging.getLogger("epidemic.sir")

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
    """SIR model with parameter validation and edge-case handling."""

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user)
        # If only N is supplied, derive S0 = N - I0 - R0 so the configuration is consistent.
        if "S0" not in user and all(
            is_finite_number(cfg[k]) for k in ("N", "I0", "R0")
        ):
            cfg["S0"] = cfg["N"] - cfg["I0"] - cfg["R0"]
        self.config = cfg
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.gamma = cfg["gamma"]
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.R0 = cfg["R0"]  # initial number of recovered individuals
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self.validate_parameters()

    def validate_parameters(self):
        """Detect parameter anomalies and raise ValueError listing them all.

        Checked anomalies include: negative or non-numeric rates, rates out of
        range, invalid population, negative or inconsistent initial conditions
        (sum must equal N), invalid simulation length and invalid time step.
        """
        errors = []
        errors += check_population(
            self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0}
        )
        errors += check_rate("transmission rate beta", self.beta, upper=10.0)
        errors += check_rate("recovery rate gamma", self.gamma, upper=10.0)
        errors += check_time(self.days, self.dt)
        raise_on_errors("SIR", errors)
        if self.gamma == 0:
            logger.info("gamma = 0: recovery disabled, SIR reduces to the SI model")

    def basic_reproduction_number(self):
        """Return R0 = beta / gamma; infinite when gamma = 0."""
        if self.gamma == 0:
            return math.inf
        return self.beta / self.gamma

    def run_simulation(self):
        """Integrate the model and return {"S", "I", "R"} arrays (days + 1 values)."""
        self.validate_parameters()

        def derivative(y):
            s, i, _ = y
            new_infections = self.beta * s * i / self.N
            recoveries = self.gamma * i
            return np.array([-new_infections, new_infections - recoveries, recoveries])

        traj = integrate_rk4(
            derivative, [self.S0, self.I0, self.R0], self.days, self.dt
        )
        return {"S": traj[:, 0], "I": traj[:, 1], "R": traj[:, 2]}
