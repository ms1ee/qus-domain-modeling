"""Susceptible-Infectious (SI) epidemic model.

Equations (N = total population, lambda = beta * r):
    dS/dt = -lambda * S * I / N
    dI/dt =  lambda * S * I / N
"""

import numpy as np

from models.common import (
    check_dt,
    check_days,
    check_nonnegative,
    check_population_split,
    check_positive,
    rk4_integrate,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """SI model with transmission rate beta and contact rate r.

    Config keys: N, beta, r, S0, I0, days, dt. When S0 is omitted it is
    computed as N - I0.
    """

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user)

        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.r = check_nonnegative("r", cfg["r"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        s0 = user.get("S0")
        self.S0 = (self.N - self.I0) if s0 is None else check_nonnegative("S0", s0)
        check_population_split(self.N, {"S0": self.S0, "I0": self.I0})
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with "S" and "I" numpy arrays (one value per day, day 0..days)
            and "time" (day index array).
        """
        lam = self.beta * self.r
        n_pop = self.N

        def rhs(y):
            s, i = y
            infection = lam * s * i / n_pop
            return np.array([-infection, infection])

        states = rk4_integrate(rhs, [self.S0, self.I0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": states[:, 0].copy(),
            "I": states[:, 1].copy(),
        }
