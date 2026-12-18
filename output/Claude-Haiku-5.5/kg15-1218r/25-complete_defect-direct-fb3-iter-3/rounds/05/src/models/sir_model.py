"""Susceptible-Infectious-Recovered (SIR) model.

dS/dt = -beta * S * I / N
dI/dt =  beta * S * I / N - gamma * I
dR/dt =  gamma * I

The basic reproduction number is R0 = beta / gamma.
"""

import numpy as np

from models._checks import (
    check_days,
    check_dt,
    check_nonnegative,
    check_population_split,
    check_positive,
    merge_config,
)
from models.ode_utils import integrate_daily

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


class SIRModel:
    """Deterministic SIR model. ``R0`` in the config is the initial recovered count."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.R0 = check_nonnegative("R0", cfg["R0"])
        if cfg["S0"] is None:
            self.S0 = check_nonnegative("S0", self.N - self.I0 - self.R0)
        else:
            self.S0 = check_nonnegative("S0", cfg["S0"])
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        check_population_split(self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0})
        self.basic_reproduction_number = self.beta / self.gamma

    def run_simulation(self):
        """Integrate the model and return S, I, R arrays sampled at days 0..days."""
        population, beta, gamma = self.N, self.beta, self.gamma

        def rhs(y):
            s, i, _ = y
            new_infections = beta * s * i / population
            return np.array([-new_infections, new_infections - gamma * i, gamma * i])

        traj = integrate_daily(rhs, [self.S0, self.I0, self.R0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
            "R": traj[:, 2].copy(),
        }
