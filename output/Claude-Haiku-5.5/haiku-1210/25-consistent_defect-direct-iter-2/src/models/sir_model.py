"""Susceptible-Infectious-Recovered (SIR) model with parameter validation.

Equations:
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

Basic reproduction number: R0 = beta / gamma.
Setting gamma = 0 turns the model into the SI model (R0 is then infinite).
"""

import logging

import numpy as np

from models.integrator import rk4_integrate
from models.validation import (
    check_non_negative,
    check_population,
    check_positive,
    check_range,
    check_time,
)

logger = logging.getLogger("sir_model")

MAX_PLAUSIBLE_BETA = 10.0
MAX_PLAUSIBLE_GAMMA = 10.0

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}


def basic_reproduction_number(beta, gamma):
    """Compute R0 = beta / gamma without raising division errors.

    Returns:
        0.0 when there is no transmission (beta == 0),
        +inf when recovery is absent (gamma == 0, beta > 0),
        beta / gamma otherwise.
    """
    if beta == 0:
        return 0.0
    if gamma == 0:
        return float("inf")
    return beta / gamma


class SIRModel:
    """Deterministic SIR epidemic model integrated with RK4."""

    def __init__(self, config=None):
        user = dict(config) if config else {}
        cfg = {**DEFAULT_CONFIG, **user}

        # Population and initial conditions (abnormal values are rejected here).
        self.N = check_positive("Total population N", cfg["N"])
        self.I0 = check_non_negative("Initial infected I0", cfg["I0"])
        self.R0 = check_non_negative("Initial recovered R0", cfg["R0"])
        if "S0" in user:
            self.S0 = check_non_negative("Initial susceptible S0", user["S0"])
        else:
            self.S0 = self.N - self.I0 - self.R0
        check_population(self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0})

        # Rates: negative values and out-of-range values are rejected.
        beta = check_non_negative("Transmission rate beta", cfg["beta"])
        self.beta = check_range("Transmission rate beta", beta, 0.0, MAX_PLAUSIBLE_BETA)
        gamma = check_non_negative("Recovery rate gamma", cfg["gamma"])
        self.gamma = check_range("Recovery rate gamma", gamma, 0.0, MAX_PLAUSIBLE_GAMMA)

        # Time parameters (incorrect step sizes or lengths are rejected).
        self.days, self.dt = check_time(cfg["days"], cfg["dt"])

        # Edge cases: gamma = 0 is valid and reduces the model to SI dynamics.
        self.basic_reproduction = basic_reproduction_number(self.beta, self.gamma)
        if self.gamma == 0:
            logger.warning(
                "gamma=0: no recovery; the model reduces to the SI model and R0 is infinite."
            )

        self.config = cfg
        self.time = np.arange(self.days + 1, dtype=float)
        self.result = None

    def _derivatives(self, y):
        """Right-hand side of the SIR equations for state y = [S, I, R]."""
        s_val, i_val, _ = y
        new_infections = self.beta * s_val * i_val / self.N
        recoveries = self.gamma * i_val
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with numpy arrays "S", "I", "R" (one value per day, day 0 to days).
        """
        traj = rk4_integrate(
            self._derivatives, [self.S0, self.I0, self.R0], self.days, self.dt
        )
        self.time = np.arange(self.days + 1, dtype=float)
        self.result = {
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
            "R": traj[:, 2].copy(),
        }
        return self.result
