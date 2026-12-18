"""Susceptible-Infectious-Recovered (SIR) model.

Equations (rates per day):
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
The basic reproduction number is R0 = beta / gamma.
"""

import numpy as np

from models.numerics import (
    integrate_rk4_daily,
    merge_config,
    require_days,
    require_finite,
    require_initial_within_population,
    require_non_negative,
    require_positive,
    require_time_step,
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
    """Deterministic SIR model.

    Config key ``R0`` is the initial number of recovered individuals; the basic
    reproduction number is exposed as ``basic_reproduction_number``.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        gamma = require_finite("gamma", cfg["gamma"])
        if gamma <= 0:
            raise ValueError(
                f"recovery rate gamma must be positive (got {gamma}); "
                "R0 = beta/gamma is undefined and infectious periods are infinite")
        self.gamma = gamma
        self.S0 = require_non_negative("S0", cfg["S0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R0_initial = require_non_negative("R0", cfg["R0"])
        require_initial_within_population(
            self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0_initial})
        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])

    @property
    def basic_reproduction_number(self):
        """Basic reproduction number R0 = beta / gamma."""
        return self.beta / self.gamma

    def run_simulation(self):
        """Integrate the model and return daily S, I, R arrays plus "time"."""
        beta, gamma, population = self.beta, self.gamma, self.N

        def rhs(y):
            s, i, _ = y
            infection = beta * s * i / population
            return np.array([-infection, infection - gamma * i, gamma * i])

        traj = integrate_rk4_daily(
            rhs, [self.S0, self.I0, self.R0_initial], self.days, self.dt)
        return {
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
            "R": traj[:, 2].copy(),
            "time": np.arange(self.days + 1),
        }
