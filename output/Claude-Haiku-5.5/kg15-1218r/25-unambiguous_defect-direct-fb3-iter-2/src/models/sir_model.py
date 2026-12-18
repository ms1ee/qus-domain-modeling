"""Susceptible-Infectious-Recovered (SIR) model.

Equations:
    dS/dt = -beta * S * I / N
    dI/dt = +beta * S * I / N - gamma * I
    dR/dt = +gamma * I
Basic reproduction number: R0 = beta / gamma.

Parameter errors (negative transmission rate, zero or negative recovery rate,
inconsistent initial counts) are reported by raising ValueError, because the basic
reproduction number R0 = beta / gamma is undefined for a zero recovery rate.
"""

import logging

import numpy as np

from config import SIR_DEFAULTS
from models.integrator import rk4_integrate
from validation import (
    check_days,
    check_finite,
    check_non_negative,
    check_population_split,
    check_positive,
    check_result_consistency,
    check_time_step,
)

logger = logging.getLogger(__name__)


class SIRModel:
    """SIR epidemic model.

    ``R0`` in the configuration is the initial number of recovered individuals.
    """

    def __init__(self, config=None):
        params = dict(SIR_DEFAULTS)
        if config is not None:
            params.update(config)
        self.N = check_positive("N", params["N"])
        self.beta = check_non_negative("beta", params["beta"])
        gamma = check_finite("gamma", params["gamma"])
        if gamma <= 0:
            raise ValueError(
                "recovery rate gamma must be greater than 0 (a zero or negative recovery "
                f"rate makes R0 = beta/gamma undefined), got {gamma}"
            )
        self.gamma = gamma
        self.S0 = check_non_negative("S0", params["S0"])
        self.I0 = check_non_negative("I0", params["I0"])
        self.R0 = check_non_negative("R0", params["R0"])
        self.days = check_days(params["days"])
        self.dt = check_time_step(params["dt"])
        check_population_split(self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0})

    @property
    def basic_reproduction_number(self) -> float:
        """Basic reproduction number R0 = beta / gamma."""
        return self.beta / self.gamma

    def _derivatives(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SIR equations."""
        s, i, _ = y
        infection = self.beta * s * i / self.N
        recovery = self.gamma * i
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self) -> dict:
        """Run the simulation; returns arrays "S", "I", "R" with one value per day (0..days)."""
        traj = rk4_integrate(
            self._derivatives, [self.S0, self.I0, self.R0], self.days, self.dt
        )
        result = {"S": traj[:, 0], "I": traj[:, 1], "R": traj[:, 2]}
        check_result_consistency(result, total=self.N, compartments=("S", "I", "R"))
        return result
