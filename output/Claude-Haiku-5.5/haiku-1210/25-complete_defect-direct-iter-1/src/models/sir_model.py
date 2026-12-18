"""Susceptible-Infectious-Recovered (SIR) model.

Frequency-dependent form for population N:
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
Basic reproduction number as specified by the PRD: R0 = beta / gamma.
"""

import numpy as np

from models.numerics import (check_population, merge_config, rk4_daily,
                             steps_per_day, validate_days, validate_non_negative,
                             validate_positive)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,     # None -> N - I0 - R0
    "I0": 1,
    "R0": 0,        # initial number of recovered individuals
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """SIR epidemic model integrated with a daily-output RK4 solver."""

    def __init__(self, config=None):
        """Create the model. config keys: N, beta, gamma, S0, I0, R0, days, dt.

        Note: the config key R0 is the initial recovered count; the basic
        reproduction number is available as `basic_reproduction_number`.
        """
        cfg = merge_config(DEFAULT_CONFIG, config)
        if cfg["S0"] is None:
            cfg["S0"] = cfg["N"] - cfg["I0"] - cfg["R0"]
        self.config = cfg
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.gamma = cfg["gamma"]
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.R0 = cfg["R0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self._validate()
        self.basic_reproduction_number = self.beta / self.gamma

    def _validate(self):
        """Parameter validity checks; raises ValueError with a descriptive message."""
        validate_positive("N", self.N)
        validate_non_negative("beta", self.beta)
        validate_positive("gamma", self.gamma)
        validate_non_negative("S0", self.S0)
        validate_non_negative("I0", self.I0)
        validate_non_negative("R0", self.R0)
        check_population(self.S0 + self.I0 + self.R0, self.N, "S0 + I0 + R0")
        self.days = validate_days(self.days)
        steps_per_day(self.dt)

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with numpy arrays "S", "I", "R", one value per day from
        day 0 to day `days` (length days + 1).
        """

        def rhs(y):
            s_val, i_val, _ = y
            new_infections = self.beta * s_val * i_val / self.N
            recoveries = self.gamma * i_val
            return np.array([-new_infections, new_infections - recoveries, recoveries])

        out = rk4_daily(rhs, [self.S0, self.I0, self.R0], self.days, self.dt)
        return {"S": out[:, 0].copy(), "I": out[:, 1].copy(), "R": out[:, 2].copy()}
