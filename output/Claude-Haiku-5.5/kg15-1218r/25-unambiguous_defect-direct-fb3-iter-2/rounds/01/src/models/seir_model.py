"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations (force of infection lambda = beta * r * (I + epsilon * E) / N):
    dS/dt = -lambda * S
    dE/dt = +lambda * S - sigma * E
    dI/dt = +sigma * E - gamma * I
    dR/dt = +gamma * I

``epsilon`` is the relative infectiousness of exposed individuals during the
incubation period (0 = not infectious, the standard SEIR assumption).
Basic reproduction number: R0 = beta * r * (epsilon / sigma + 1 / gamma).
"""

import logging
import math

import numpy as np

from config import SEIR_DEFAULTS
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


class SEIRModel:
    """SEIR epidemic model with contact rate r and transmission rate beta."""

    def __init__(self, config=None):
        params = dict(SEIR_DEFAULTS)
        if config is not None:
            params.update(config)
        self.N = check_positive("N", params["N"])
        self.beta = check_non_negative("beta", params["beta"])
        self.sigma = check_non_negative("sigma", params["sigma"])
        self.gamma = check_non_negative("gamma", params["gamma"])
        self.r = check_non_negative("r", params["r"])
        self.epsilon = check_non_negative("epsilon", params["epsilon"])
        self.S0 = check_non_negative("S0", params["S0"])
        self.E0 = check_non_negative("E0", params["E0"])
        self.I0 = check_non_negative("I0", params["I0"])
        self.R0 = check_non_negative("R0", params["R0"])
        self.days = check_days(params["days"])
        self.dt = check_time_step(params["dt"])
        check_population_split(
            self.N, {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0}
        )

    @property
    def basic_reproduction_number(self) -> float:
        """Basic reproduction number including latent-period infectiousness."""
        contact = self.beta * self.r
        if contact == 0:
            return 0.0
        infectious_term = math.inf if self.gamma == 0 else 1.0 / self.gamma
        if self.epsilon == 0:
            latent_term = 0.0
        else:
            latent_term = math.inf if self.sigma == 0 else self.epsilon / self.sigma
        return contact * (latent_term + infectious_term)

    def _derivatives(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SEIR equations."""
        s, e, i, _ = y
        force = self.beta * self.r * s * (i + self.epsilon * e) / self.N
        progression = self.sigma * e
        recovery = self.gamma * i
        return np.array([-force, force - progression, progression - recovery, recovery])

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns arrays "S", "E", "I", "R", "time" (day numbers 0..days) and the float
        "R0_basic" (basic reproduction number).
        """
        traj = rk4_integrate(
            self._derivatives, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt
        )
        result = {
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "time": np.arange(self.days + 1, dtype=float),
        }
        check_result_consistency(result, total=self.N, compartments=("S", "E", "I", "R"))
        result["R0_basic"] = float(self.basic_reproduction_number)
        return result
