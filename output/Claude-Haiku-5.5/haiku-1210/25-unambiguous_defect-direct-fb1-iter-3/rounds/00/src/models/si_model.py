"""SI (Susceptible-Infectious) epidemic model (PRD 2.1)."""

import numpy as np

from config import DEFAULT_CONFIG
from models._common import (
    check_days,
    check_dt,
    check_nonnegative,
    check_population,
    check_positive,
    merge_config,
    rk4_integrate,
)


class SIModel:
    """Deterministic SI model with new infections beta * r * S * I / N.

    Config keys: N, beta, r, S0, I0, days, dt. S0 defaults to N - I0.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG["si"], config)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.r = check_nonnegative("r", cfg["r"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.S0 = check_nonnegative("S0", cfg.get("S0", self.N - self.I0))
        check_population(self.N, {"S0": self.S0, "I0": self.I0})
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])

    def _rhs(self, _t, y):
        """Right-hand side of the SI equations."""
        susceptible, infectious = y
        new_infections = self.beta * self.r * susceptible * infectious / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Run the simulation; returns arrays "S" and "I" for days 0..days."""
        traj = rk4_integrate(self._rhs, [self.S0, self.I0], self.days, self.dt)
        return {"S": traj[:, 0], "I": traj[:, 1]}
