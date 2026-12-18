"""Susceptible-Exposed-Infectious-Recovered (SEIR) model."""

import numpy as np

from config import get_parameters
from models.ode_utils import rk4_integrate
from validation import (
    require_nonnegative,
    require_positive,
    require_positive_int,
    require_population_split,
)


class SEIRModel:
    """SEIR model with optional infectiousness during the latent period.

    dS/dt = -force * S
    dE/dt =  force * S - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I
    with force = beta * r * (I + epsilon * E) / N.

    ``epsilon`` = 0 means exposed individuals are not infectious.
    Basic reproduction number: R0_basic = beta * r / gamma.
    """

    def __init__(self, config=None):
        cfg = get_parameters("seir", config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.sigma = require_positive("sigma", cfg["sigma"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.r = require_nonnegative("r", cfg["r"])
        self.epsilon = require_nonnegative("epsilon", cfg["epsilon"])
        self.S0 = require_nonnegative("S0", cfg["S0"])
        self.E0 = require_nonnegative("E0", cfg["E0"])
        self.I0 = require_nonnegative("I0", cfg["I0"])
        self.R0 = require_nonnegative("R0", cfg["R0"])
        require_population_split(
            self.N, {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0}
        )
        self.days = require_positive_int("days", cfg["days"])
        self.dt = require_positive("dt", cfg["dt"])
        self.R0_basic = self.beta * self.r / self.gamma
        self.config = cfg

    @property
    def basic_reproduction_number(self):
        """Alias of ``R0_basic``."""
        return self.R0_basic

    def _rhs(self, y):
        """Right-hand side of the SEIR equations."""
        susceptible, exposed, infected, _ = y
        force = self.beta * self.r * susceptible * (infected + self.epsilon * exposed) / self.N
        progression = self.sigma * exposed
        recovery = self.gamma * infected
        return np.array([-force, force - progression, progression - recovery, recovery])

    def run_simulation(self):
        """Simulate and return arrays S, E, I, R, time and the scalar R0_basic."""
        traj = rk4_integrate(
            self._rhs, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt
        )
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "R0_basic": float(self.R0_basic),
        }
