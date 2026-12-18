"""Standard SEIR model.

The effective contact rate is ``beta * r``. An optional ``latent_infectivity``
parameter lets exposed individuals transmit with a relative weight, which is
used by the latent-period comparison study (0 = no transmission while exposed).
"""

import logging

import numpy as np

from config import SEIR_CONFIG
from models.base import (
    check_initial_conditions,
    check_nonnegative,
    check_population,
    check_rate,
    check_time_parameters,
    integrate_rk4,
    merge_config,
)

logger = logging.getLogger(__name__)


class SEIRModel:
    """SEIR model with contact rate ``r`` and transmission rate ``beta``."""

    def __init__(self, config=None):
        cfg = merge_config(SEIR_CONFIG, config)
        self.N = check_population(cfg["N"])
        self.beta = check_rate("beta", cfg["beta"])
        self.sigma = check_rate("sigma", cfg["sigma"])
        self.gamma = check_rate("gamma", cfg["gamma"], upper=1.0)
        self.r = check_rate("r", cfg["r"])
        self.latent_infectivity = check_rate("latent_infectivity", cfg["latent_infectivity"])
        self.E0 = check_nonnegative("E0", cfg["E0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.R0_init = check_nonnegative("R0", cfg["R0"])
        s0 = cfg["S0"] if cfg["S0"] is not None else self.N - self.E0 - self.I0 - self.R0_init
        self.S0 = check_nonnegative("S0", s0)
        check_initial_conditions(self.N, {"S0": self.S0, "E0": self.E0,
                                          "I0": self.I0, "R0": self.R0_init})
        self.days, self.dt = check_time_parameters(cfg["days"], cfg["dt"])
        self.R0_basic = self._compute_r0()

    def _compute_r0(self):
        """Basic reproduction number beta*r/gamma with division-by-zero protection."""
        if self.gamma == 0:
            logger.warning("gamma=0: recovery is disabled; R0 = beta*r/gamma is undefined "
                           "(reported as inf).")
            return float("inf")
        return self.beta * self.r / self.gamma

    def _rhs(self, y):
        """Right-hand side of the SEIR ODE system."""
        susceptible, exposed, infected, _ = y
        force = self.beta * self.r * (infected + self.latent_infectivity * exposed) / self.N
        new_infections = force * susceptible
        return np.array([
            -new_infections,
            new_infections - self.sigma * exposed,
            self.sigma * exposed - self.gamma * infected,
            self.gamma * infected,
        ])

    def run_simulation(self):
        """Run the simulation and return daily arrays for S, E, I, R and time."""
        traj = integrate_rk4(self._rhs, [self.S0, self.E0, self.I0, self.R0_init],
                             self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "R0_basic": float(self.R0_basic),
        }
