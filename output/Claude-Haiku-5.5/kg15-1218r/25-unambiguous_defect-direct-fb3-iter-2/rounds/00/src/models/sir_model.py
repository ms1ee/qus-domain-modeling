"""Susceptible-Infectious-Recovered (SIR) model.

Equations:
    dS/dt = -beta * S * I / N
    dI/dt = +beta * S * I / N - gamma * I
    dR/dt = +gamma * I
Basic reproduction number: R0 = beta / gamma.
"""

import logging

import numpy as np

from config import SIR_DEFAULTS
from models.integrator import rk4_integrate
from validation import (
    check_days,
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
    A zero recovery rate is accepted (no recovery, R0 = infinity); negative rates
    or counts raise ``ValueError`` with a descriptive message.
    """

    def __init__(self, config=None):
        params = dict(SIR_DEFAULTS)
        if config is not None:
            params.update(config)
        self.N = check_positive("N", params["N"])
        self.beta = check_non_negative("beta", params["beta"])
        self.gamma = check_non_negative("gamma", params["gamma"])
        self.S0 = check_non_negative("S0", params["S0"])
        self.I0 = check_non_negative("I0", params["I0"])
        self.R0 = check_non_negative("R0", params["R0"])
        self.days = check_days(params["days"])
        self.dt = check_time_step(params["dt"])
        check_population_split(self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0})
        if self.gamma == 0:
            logger.warning("recovery rate gamma is 0: no recovery, basic reproduction number is infinite")

    @property
    def basic_reproduction_number(self) -> float:
        """Basic reproduction number R0 = beta / gamma (infinity when gamma is 0)."""
        if self.gamma == 0:
            return float("inf")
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
