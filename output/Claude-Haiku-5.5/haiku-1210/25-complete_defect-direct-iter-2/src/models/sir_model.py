"""Susceptible-Infectious-Recovered (SIR) model.

Equations (N-normalised):
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
The basic reproduction number is R0 = beta / gamma.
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
from settings import SIR_DEFAULTS


class SIRModel:
    """SIR model. The config key ``R0`` is the initial number of recovered individuals."""

    def __init__(self, config=None):
        """Create the model.

        Args:
            config: dict with keys N, beta, gamma, S0, I0, R0 (initial recovered),
                days, dt. None selects the PRD values.

        Raises:
            ValueError: if a parameter is invalid or the compartments do not sum to N.
        """
        cfg = merge_config(SIR_DEFAULTS, config, s_key="S0", init_keys=("I0", "R0"))
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.S0 = check_non_negative("S0", cfg["S0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.R0 = check_non_negative("R0", cfg["R0"])
        self.days = check_int("days", cfg["days"], 1)
        self.dt = check_dt(cfg["dt"])
        check_population_balance("S0 + I0 + R0", [self.S0, self.I0, self.R0], self.N)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = None
        self.I = None
        self.R = None

    def basic_reproduction_number(self):
        """Return the basic reproduction number R0 = beta / gamma."""
        return self.beta / self.gamma

    def _derivatives(self, y):
        """Right-hand side of the SIR system."""
        s, i, _r = y
        new_cases = self.beta * s * i / self.N
        recoveries = self.gamma * i
        return np.array([-new_cases, new_cases - recoveries, recoveries])

    def run_simulation(self):
        """Integrate the model.

        Returns:
            dict with keys "S", "I", "R": numpy arrays, one value per day.
        """
        traj = rk4_integrate(
            self._derivatives, [self.S0, self.I0, self.R0], self.days, self.dt
        )
        self.S = traj[:, 0].copy()
        self.I = traj[:, 1].copy()
        self.R = traj[:, 2].copy()
        return {"S": self.S, "I": self.I, "R": self.R}
