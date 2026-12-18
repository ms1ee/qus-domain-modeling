"""Susceptible-Infected-Recovered (SIR) model."""

import numpy as np

from models.numerics import (check_nonnegative, check_population_total,
                             check_positive, integrate_rk4, merge_config,
                             validate_days)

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
    """SIR model with transmission rate beta and recovery rate gamma.

    ``R0`` in the configuration is the initial number of recovered individuals.
    The basic reproduction number beta/gamma is stored in
    ``basic_reproduction_number``.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.R0 = check_nonnegative("R0", cfg["R0"])
        s0 = cfg["S0"] if cfg["S0"] is not None else self.N - self.I0 - self.R0
        self.S0 = check_nonnegative("S0", s0)
        check_population_total(self.S0 + self.I0 + self.R0, self.N, "SIR initial state")
        self.days = validate_days(cfg["days"])
        self.dt = check_positive("dt", cfg["dt"])
        self.basic_reproduction_number = self.beta / self.gamma

    def run_simulation(self):
        """Integrate the SIR equations; returns time, S, I and R arrays."""
        def deriv(y):
            s, i, _ = y
            infection = self.beta * s * i / self.N
            recovery = self.gamma * i
            return np.array([-infection, infection - recovery, recovery])

        traj = integrate_rk4(deriv, [self.S0, self.I0, self.R0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
            "R": traj[:, 2].copy(),
        }
