"""Susceptible-Infectious-Recovered (SIR) model.

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

The PRD defines the basic reproduction number as R0 = beta / gamma.
"""

import numpy as np

from models._ode import integrate_daily, merge_config
from validation import (check_non_negative, check_population, check_positive,
                        check_positive_int, check_time_step)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """Deterministic SIR model."""

    def __init__(self, config=None):
        """Create the model.

        Args:
            config: Optional dictionary with keys N, beta, gamma, S0, I0, R0,
                days, dt. ``R0`` is the initial recovered count; S0 defaults
                to N - I0 - R0.

        Raises:
            ValueError: If a parameter is invalid (for example gamma <= 0).
        """
        user_config = config if config is not None else {}
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.initial_recovered = check_non_negative("R0", cfg["R0"])
        if "S0" in user_config:
            s0 = user_config["S0"]
        else:
            s0 = self.N - self.I0 - self.initial_recovered
        self.S0 = check_non_negative("S0", s0)
        self.N = check_population(
            self.N,
            {"S0": self.S0, "I0": self.I0, "R0": self.initial_recovered},
        )
        self.days = check_positive_int("days", cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        self.basic_reproduction_number = self.beta / self.gamma

    def _rhs(self, y, t):
        """Right-hand side of the SIR equations."""
        susceptible, infectious, _ = y
        new_infections = self.beta * susceptible * infectious / self.N
        recoveries = self.gamma * infectious
        return [-new_infections, new_infections - recoveries, recoveries]

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict: Keys "time", "S", "I", "R" (numpy arrays, one value per day).
        """
        y0 = [self.S0, self.I0, self.initial_recovered]
        solution = integrate_daily(self._rhs, y0, self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": solution[:, 0].copy(),
            "I": solution[:, 1].copy(),
            "R": solution[:, 2].copy(),
        }
