"""Susceptible-Infectious-Recovered (SIR) epidemic model.

Equations:
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
Basic reproduction number: R0 = beta / gamma.
"""

import numpy as np

from models.common import (
    check_dt,
    check_days,
    check_nonnegative,
    check_population_split,
    check_positive,
    rk4_integrate,
    to_float,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "I0": 1,
    "R0": 0,          # initial number of recovered individuals
    "days": 100,
    "dt": 1.0,
}


class SIRModel:
    """SIR model.

    Config keys: N, beta, gamma, S0, I0, R0 (initial recovered count), days, dt.
    When S0 is omitted it is computed as N - I0 - R0.

    Invalid parameters raise ValueError with a descriptive message:
    negative transmission rate, zero or negative recovery rate, inconsistent
    initial conditions, etc.
    """

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user)

        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("transmission rate beta", cfg["beta"])

        gamma = to_float("recovery rate gamma", cfg["gamma"])
        if gamma <= 0:
            raise ValueError(
                "recovery rate gamma must be positive; R0 = beta/gamma is "
                f"undefined for gamma={cfg['gamma']!r}"
            )
        self.gamma = gamma

        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.initial_recovered = check_nonnegative("R0", cfg["R0"])
        s0 = user.get("S0")
        self.S0 = (
            (self.N - self.I0 - self.initial_recovered)
            if s0 is None
            else check_nonnegative("S0", s0)
        )
        check_population_split(
            self.N,
            {"S0": self.S0, "I0": self.I0, "R0": self.initial_recovered},
        )
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])

    @property
    def basic_reproduction_number(self):
        """Basic reproduction number R0 = beta / gamma."""
        return self.beta / self.gamma

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with "S", "I", "R" numpy arrays (day 0..days) and "time".
        """
        beta, gamma, n_pop = self.beta, self.gamma, self.N

        def rhs(y):
            s, i, _ = y
            infection = beta * s * i / n_pop
            recovery = gamma * i
            return np.array([-infection, infection - recovery, recovery])

        states = rk4_integrate(
            rhs,
            [self.S0, self.I0, self.initial_recovered],
            self.days,
            self.dt,
        )
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": states[:, 0].copy(),
            "I": states[:, 1].copy(),
            "R": states[:, 2].copy(),
        }
