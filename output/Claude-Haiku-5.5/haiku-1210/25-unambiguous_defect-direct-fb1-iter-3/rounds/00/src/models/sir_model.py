"""SIR (Susceptible-Infectious-Recovered) epidemic model (PRD 2.1)."""

import numpy as np

from config import DEFAULT_CONFIG
from models._common import (
    check_days,
    check_dt,
    check_nonnegative,
    check_population,
    check_positive,
    check_recovery_rate,
    merge_config,
    rk4_integrate,
)


class SIRModel:
    """Deterministic SIR model.

    Config keys: N, beta, gamma, S0, I0, R0, days, dt.
    Note that ``R0`` in the configuration is the initial number of recovered
    individuals; the basic reproduction number is available through the
    ``basic_reproduction_number`` property.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG["sir"], config)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.gamma = check_recovery_rate(cfg["gamma"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.R0 = check_nonnegative("R0", cfg["R0"])
        self.S0 = check_nonnegative(
            "S0", cfg.get("S0", self.N - self.I0 - self.R0))
        check_population(self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0})
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])

    @property
    def basic_reproduction_number(self):
        """Basic reproduction number R0 = beta / gamma."""
        return self.beta / self.gamma

    def _rhs(self, _t, y):
        """Right-hand side of the SIR equations."""
        susceptible, infectious, _recovered = y
        new_infections = self.beta * susceptible * infectious / self.N
        recoveries = self.gamma * infectious
        return np.array([-new_infections,
                         new_infections - recoveries,
                         recoveries])

    def run_simulation(self):
        """Run the simulation; returns arrays "S", "I", "R" for days 0..days."""
        traj = rk4_integrate(self._rhs,
                             [self.S0, self.I0, self.R0],
                             self.days, self.dt)
        return {"S": traj[:, 0], "I": traj[:, 1], "R": traj[:, 2]}
