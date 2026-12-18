"""Susceptible-Infectious (SI) model.

Equations (contact-based, N-normalised):
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

import numpy as np

from models.common import (
    check_dt,
    check_int,
    check_non_negative,
    check_population_balance,
    check_positive,
    merge_config,
    rk4_integrate,
)
from settings import SI_DEFAULTS


class SIModel:
    """SI model with total population N, transmission rate beta and contact rate r."""

    def __init__(self, config=None):
        """Create the model.

        Args:
            config: dict with keys N, beta, r, S0, I0, days, dt (None = PRD values).

        Raises:
            ValueError: if a parameter is invalid.
        """
        cfg = merge_config(SI_DEFAULTS, config, s_key="S0", init_keys=("I0",))
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.r = check_non_negative("r", cfg["r"])
        self.S0 = check_non_negative("S0", cfg["S0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.days = check_int("days", cfg["days"], 1)
        self.dt = check_dt(cfg["dt"])
        check_population_balance("S0 + I0", [self.S0, self.I0], self.N)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = None
        self.I = None

    def _derivatives(self, y):
        """Right-hand side of the SI system."""
        s, i = y
        new_cases = self.beta * self.r * s * i / self.N
        return np.array([-new_cases, new_cases])

    def run_simulation(self):
        """Integrate the model over ``days`` days.

        Returns:
            dict with keys "S" and "I": numpy arrays with one value per day
            from day 0 to day ``days``.
        """
        traj = rk4_integrate(self._derivatives, [self.S0, self.I0], self.days, self.dt)
        self.S = traj[:, 0].copy()
        self.I = traj[:, 1].copy()
        return {"S": self.S, "I": self.I}
