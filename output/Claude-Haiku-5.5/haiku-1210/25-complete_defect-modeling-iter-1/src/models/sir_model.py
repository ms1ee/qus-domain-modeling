"""Susceptible-Infectious-Recovered (SIR) model.

Equations:
    dS/dt = -beta*S*I/N
    dI/dt = beta*S*I/N - gamma*I
    dR/dt = gamma*I
The basic reproduction number is R0 = beta / gamma.
"""

import numpy as np

from models._integrators import integrate_daily
from settings import (
    SIR_CONFIG,
    check_compartments,
    check_days,
    check_nonnegative,
    check_positive,
    check_time_step,
    merge_config,
)


class SIRModel:
    """Deterministic SIR model integrated with RK4."""

    def __init__(self, config=None):
        """Create the model.

        config keys: N, beta, gamma, S0, I0, R0 (initial recovered count),
        days, dt. Raises ValueError for invalid parameters.
        """
        cfg = merge_config(SIR_CONFIG, config)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.S0 = check_nonnegative("S0", cfg["S0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        # "R0" in the configuration is the initial recovered count (PRD convention).
        self.initial_recovered = check_nonnegative("R0", cfg["R0"])
        self.days = check_days(cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        check_compartments(
            self.N,
            {"S0": self.S0, "I0": self.I0, "R0": self.initial_recovered},
        )
        self.basic_reproduction_number = self.beta / self.gamma

    def _derivatives(self, y):
        """Right-hand side of the SIR system."""
        susceptible, infectious, _recovered = y
        new_infections = self.beta * susceptible * infectious / self.N
        recoveries = self.gamma * infectious
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self):
        """Run the simulation.

        Returns
        -------
        dict with keys "S", "I", "R": numpy arrays, one value per day from
        day 0 to day ``days``.
        """
        solution = integrate_daily(
            self._derivatives,
            [self.S0, self.I0, self.initial_recovered],
            self.days,
            self.dt,
        )
        return {
            "S": solution[:, 0].copy(),
            "I": solution[:, 1].copy(),
            "R": solution[:, 2].copy(),
        }
