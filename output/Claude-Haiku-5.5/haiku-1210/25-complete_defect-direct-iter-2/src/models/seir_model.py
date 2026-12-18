"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations (N-normalised):
    dS/dt = -beta * S * I / N
    dE/dt =  beta * S * I / N - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I
Basic reproduction number: R0 = beta / gamma.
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
from settings import SEIR_DEFAULTS


class SEIRModel:
    """Classic SEIR model; exposed individuals are not infectious."""

    def __init__(self, config=None):
        """Create the model.

        Args:
            config: None (PRD parameters: N=10000, S0=N-1, E0=0, I0=1, R0=0) or a
                dict with keys N, beta, sigma, gamma, S0, E0, I0, R0 (initial
                recovered), days, dt.

        Raises:
            ValueError: if a parameter is invalid.
        """
        cfg = merge_config(SEIR_DEFAULTS, config, s_key="S0", init_keys=("E0", "I0", "R0"))
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.sigma = check_non_negative("sigma", cfg["sigma"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.S0 = check_non_negative("S0", cfg["S0"])
        self.E0 = check_non_negative("E0", cfg["E0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.R0 = check_non_negative("R0", cfg["R0"])
        self.days = check_int("days", cfg["days"], 1)
        self.dt = check_dt(cfg["dt"])
        check_population_balance(
            "S0 + E0 + I0 + R0", [self.S0, self.E0, self.I0, self.R0], self.N
        )
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = self.E = self.I = self.R = None

    def basic_reproduction_number(self):
        """Return the basic reproduction number beta / gamma."""
        return self.beta / self.gamma

    def _derivatives(self, y):
        """Right-hand side of the SEIR system."""
        s, e, i, _r = y
        new_exposed = self.beta * s * i / self.N
        progression = self.sigma * e
        recoveries = self.gamma * i
        return np.array([-new_exposed, new_exposed - progression, progression - recoveries, recoveries])

    def run_simulation(self):
        """Integrate the model.

        Returns:
            dict with keys "S", "E", "I", "R" and "time" (numpy arrays, one value
            per day) and "R0_basic" (float, beta / gamma).
        """
        traj = rk4_integrate(
            self._derivatives, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt
        )
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.R = traj[:, 3].copy()
        return {
            "S": self.S,
            "E": self.E,
            "I": self.I,
            "R": self.R,
            "time": self.time.copy(),
            "R0_basic": float(self.basic_reproduction_number()),
        }
