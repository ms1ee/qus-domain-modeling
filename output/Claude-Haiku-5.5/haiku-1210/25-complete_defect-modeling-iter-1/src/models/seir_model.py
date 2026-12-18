"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations:
    dS/dt = -beta*S*I/N
    dE/dt = beta*S*I/N - sigma*E
    dI/dt = sigma*E - gamma*I
    dR/dt = gamma*I
"""

import numpy as np

from models._integrators import integrate_daily
from settings import (
    SEIR_CONFIG,
    check_compartments,
    check_days,
    check_nonnegative,
    check_positive,
    check_time_step,
    merge_config,
)


class SEIRModel:
    """Deterministic SEIR model integrated with RK4."""

    def __init__(self, config=None):
        """Create the model.

        With config=None the PRD parameters are used: N=10000, S0=N-1, E0=0,
        I0=1, R0=0 (initial recovered), beta=0.03, sigma=0.1, gamma=0.1,
        days=160. Raises ValueError for invalid parameters.
        """
        cfg = merge_config(SEIR_CONFIG, config)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.S0 = check_nonnegative("S0", cfg["S0"])
        self.E0 = check_nonnegative("E0", cfg["E0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.initial_recovered = check_nonnegative("R0", cfg["R0"])
        self.days = check_days(cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        check_compartments(
            self.N,
            {
                "S0": self.S0,
                "E0": self.E0,
                "I0": self.I0,
                "R0": self.initial_recovered,
            },
        )
        self.basic_reproduction_number = self.beta / self.gamma

    def _derivatives(self, y):
        """Right-hand side of the SEIR system."""
        susceptible, exposed, infectious, _recovered = y
        new_exposures = self.beta * susceptible * infectious / self.N
        progressions = self.sigma * exposed
        recoveries = self.gamma * infectious
        return np.array(
            [
                -new_exposures,
                new_exposures - progressions,
                progressions - recoveries,
                recoveries,
            ]
        )

    def run_simulation(self):
        """Run the simulation.

        Returns
        -------
        dict with keys "S", "E", "I", "R", "time" (numpy arrays, one value per
        day from day 0 to day ``days``) and "R0_basic" (float, beta/gamma).
        """
        solution = integrate_daily(
            self._derivatives,
            [self.S0, self.E0, self.I0, self.initial_recovered],
            self.days,
            self.dt,
        )
        return {
            "S": solution[:, 0].copy(),
            "E": solution[:, 1].copy(),
            "I": solution[:, 2].copy(),
            "R": solution[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
