"""Susceptible-Infectious (SI) model.

Equations: dS/dt = -r*beta*S*I/N, dI/dt = r*beta*S*I/N.
"""

import numpy as np

from models._integrators import integrate_daily
from settings import (
    SI_CONFIG,
    check_compartments,
    check_days,
    check_nonnegative,
    check_positive,
    check_time_step,
    merge_config,
)


class SIModel:
    """Deterministic SI model integrated with RK4."""

    def __init__(self, config=None):
        """Create the model.

        config keys: N, beta, r, S0, I0, days, dt.
        Missing keys take the PRD defaults. Raises ValueError on invalid input.
        """
        cfg = merge_config(SI_CONFIG, config)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.r = check_nonnegative("r", cfg["r"])
        self.S0 = check_nonnegative("S0", cfg["S0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.days = check_days(cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        check_compartments(self.N, {"S0": self.S0, "I0": self.I0})

    def _derivatives(self, y):
        """Right-hand side of the SI system."""
        susceptible, infectious = y
        new_infections = self.r * self.beta * susceptible * infectious / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Run the simulation.

        Returns
        -------
        dict with keys "S" and "I": numpy arrays with one value per day,
        from day 0 to day ``days`` (length days + 1).
        """
        solution = integrate_daily(
            self._derivatives, [self.S0, self.I0], self.days, self.dt
        )
        return {"S": solution[:, 0].copy(), "I": solution[:, 1].copy()}
