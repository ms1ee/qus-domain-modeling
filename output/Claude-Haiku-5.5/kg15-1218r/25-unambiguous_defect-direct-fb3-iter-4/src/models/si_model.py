"""Susceptible-Infectious (SI) model with mass-action contact transmission.

Equations (with N = S + I constant):
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

import numpy as np

from config import DEFAULT_SI_CONFIG, merge_config
from numerics import rk4_integrate
from validation import (
    check_days,
    check_dt,
    check_non_negative,
    check_population,
    check_positive,
)


class SIModel:
    """Deterministic SI model integrated with a fourth-order Runge-Kutta scheme."""

    def __init__(self, config=None):
        """Create the model.

        Args:
            config: optional dict overriding DEFAULT_SI_CONFIG
                (keys N, beta, r, S0, I0, days, dt).

        Raises:
            ValueError: if any parameter is invalid.
        """
        cfg = merge_config(DEFAULT_SI_CONFIG, config)
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.r = check_non_negative("r", cfg["r"])
        self.S0 = check_non_negative("S0", cfg["S0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        check_population(self.N, {"S0": self.S0, "I0": self.I0})
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])

    def _derivatives(self, state):
        """Return dS/dt and dI/dt for the state vector [S, I]."""
        s_val, i_val = state
        new_infections = self.beta * self.r * s_val * i_val / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Simulate from day 0 to day ``days``.

        Returns:
            dict with numpy arrays "S" and "I" (one value per day, length days+1)
            and "time" (day index).
        """
        trajectory = rk4_integrate(
            self._derivatives, [self.S0, self.I0], self.days, self.dt
        )
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": trajectory[:, 0].copy(),
            "I": trajectory[:, 1].copy(),
        }
