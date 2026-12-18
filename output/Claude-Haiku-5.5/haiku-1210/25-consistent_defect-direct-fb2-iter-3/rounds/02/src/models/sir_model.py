"""Susceptible-Infectious-Recovered (SIR) model with parameter validation.

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

The basic reproduction number is R0 = beta / gamma. Boundary conditions are
handled explicitly: a negative beta or gamma, or gamma = 0 (which makes
R0 = beta / gamma undefined), raises a ValueError with a clear message instead
of crashing with a division by zero.
"""

import logging

import numpy as np

from models.integrator import rk4_integrate
from models.validation import (
    check_initial_conditions,
    check_non_negative,
    check_population,
    check_time_parameters,
    to_finite_float,
)

logger = logging.getLogger(__name__)

_DEFAULTS = {"N": 10000, "beta": 0.05, "gamma": 0.1, "I0": 1, "R0": 0, "days": 100, "dt": 1.0}


class SIRModel:
    """Deterministic SIR model.

    Config keys: N, beta, gamma, S0, I0, R0 (initial recovered count), days, dt.
    """

    def __init__(self, config=None):
        cfg = {**_DEFAULTS, **(config or {})}
        self.N = check_population(cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        gamma_raw = to_finite_float("gamma", cfg["gamma"])
        if gamma_raw == 0.0:
            raise ValueError(
                "Boundary condition error: gamma = 0 makes the basic reproduction number "
                "R0 = beta/gamma undefined (division by zero); gamma must be greater than 0"
            )
        self.gamma = check_non_negative("gamma", gamma_raw)
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.R_init = check_non_negative("R0", cfg["R0"])
        if cfg.get("S0") is None:
            self.S0 = self.N - self.I0 - self.R_init
        else:
            self.S0 = to_finite_float("S0", cfg["S0"])
        check_initial_conditions(self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R_init})
        self.days, self.dt = check_time_parameters(cfg["days"], cfg["dt"])
        self.warnings = []

    @property
    def basic_reproduction_number(self):
        """R0 = beta / gamma (gamma is guaranteed positive by the constructor)."""
        return self.beta / self.gamma

    def _rhs(self, y):
        """Right-hand side of the SIR equations."""
        S, I, _ = y
        new_infections = self.beta * S * I / self.N
        return np.array([-new_infections, new_infections - self.gamma * I, self.gamma * I])

    def run_simulation(self):
        """Run the simulation and return daily S, I, R arrays (plus "time")."""
        traj = rk4_integrate(
            self._rhs, [self.S0, self.I0, self.R_init], self.days, self.dt
        )
        return {
            "time": np.arange(self.days + 1),
            "S": traj[:, 0],
            "I": traj[:, 1],
            "R": traj[:, 2],
        }
