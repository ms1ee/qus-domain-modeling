"""Susceptible-Infectious (SI) model.

Mass-action form with contact rate r:
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

import numpy as np

from models._ode import integrate_daily, merge_config
from validation import (check_non_negative, check_population, check_positive,
                        check_positive_int, check_time_step)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


class SIModel:
    """Deterministic SI model integrated with a fixed daily sampling grid."""

    def __init__(self, config=None):
        """Create the model.

        Args:
            config: Optional dictionary with keys N, beta, r, S0, I0, days, dt.
                S0 defaults to N - I0 when not given.

        Raises:
            ValueError: If any parameter is invalid.
        """
        user_config = config if config is not None else {}
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.r = check_non_negative("r", cfg["r"])
        self.contact_rate = self.beta * self.r
        self.I0 = check_non_negative("I0", cfg["I0"])
        s0 = user_config["S0"] if "S0" in user_config else self.N - self.I0
        self.S0 = check_non_negative("S0", s0)
        self.N = check_population(self.N, {"S0": self.S0, "I0": self.I0})
        self.days = check_positive_int("days", cfg["days"])
        self.dt = check_time_step(cfg["dt"])

    def _rhs(self, y, t):
        """Right-hand side of the SI equations."""
        susceptible, infectious = y
        new_infections = self.contact_rate * susceptible * infectious / self.N
        return [-new_infections, new_infections]

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict: Keys "time", "S", "I" (numpy arrays, one value per day from
            day 0 to day ``days``).
        """
        solution = integrate_daily(self._rhs, [self.S0, self.I0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": solution[:, 0].copy(),
            "I": solution[:, 1].copy(),
        }
