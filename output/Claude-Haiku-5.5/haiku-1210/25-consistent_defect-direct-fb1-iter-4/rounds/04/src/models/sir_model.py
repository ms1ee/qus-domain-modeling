"""Susceptible-Infectious-Recovered (SIR) epidemic model.

Equations::

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

The basic reproduction number is R0 = beta / gamma. A recovery rate of
gamma = 0 is valid and reduces the model to the SI model (R0 is infinite).
"""

import logging
import math

import numpy as np

from .numerics import rk4_integrate
from .validation import (
    as_config_dict,
    default_susceptible,
    require_initial_conditions,
    require_non_negative,
    require_population,
    require_rate,
    require_time,
)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "I0": 100,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """Deterministic SIR model integrated with a fixed-step RK4 scheme.

    Config keys: N, beta, gamma, S0, I0, R0 (initial recovered count), days, dt.
    Parameter errors are reported by raising ``ValueError``.
    """

    def __init__(self, config=None):
        user_cfg = as_config_dict(config)
        cfg = {**DEFAULT_CONFIG, **user_cfg}
        if "S0" not in user_cfg:
            cfg["S0"] = default_susceptible(cfg["N"], cfg["I0"], cfg["R0"])
        self.config = cfg
        self.N = require_population(cfg["N"])
        self.beta = require_rate("beta", cfg["beta"])
        # A per-day recovery rate above 1 would mean recovery in under a day.
        self.gamma = require_rate("gamma", cfg["gamma"], upper=1.0)
        self.S0 = require_non_negative("S0", cfg["S0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R_init = require_non_negative("R0", cfg["R0"])
        require_initial_conditions(self.N, S0=self.S0, I0=self.I0, R0=self.R_init)
        self.days, self.dt = require_time(cfg["days"], cfg["dt"])
        if self.gamma == 0:
            logger.warning(
                "gamma = 0: no recovery, the SIR model reduces to the SI model; "
                "R0 = beta/gamma is infinite."
            )

    def _derivative(self, y):
        """Right-hand side of the SIR system."""
        S, I, _ = y
        new_infections = self.beta * S * I / self.N
        recoveries = self.gamma * I
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def basic_reproduction_number(self):
        """Return R0 = beta / gamma, or ``math.inf`` when gamma is zero."""
        if self.gamma == 0:
            logger.warning("gamma = 0: R0 is undefined (treated as infinite).")
            return math.inf
        return self.beta / self.gamma

    def run_simulation(self):
        """Run the simulation.

        Returns
        -------
        dict
            ``"S"``, ``"I"`` and ``"R"`` arrays with one value per day from day 0 to ``days``.
        """
        traj = rk4_integrate(
            self._derivative, [self.S0, self.I0, self.R_init], self.days, self.dt
        )
        return {
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
            "R": traj[:, 2].copy(),
        }
