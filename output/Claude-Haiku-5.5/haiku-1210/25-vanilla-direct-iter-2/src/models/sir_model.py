"""SIR (Susceptible-Infectious-Recovered) epidemic model.

Equations (per day):
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

Parameter anomalies detected (each raises ValueError with a specific message):
    1. negative values (beta, gamma, initial counts),
    2. out-of-range parameters (beta > 10, gamma > 1),
    3. gamma = 0 (R0 = beta/gamma undefined, division by zero),
    4. abnormal population (N <= 0),
    5. abnormal initial conditions (S0 + I0 + R0 != N),
    6. incorrect time parameters (days not a positive integer, dt outside (0, 1]).
"""

import logging

import numpy as np

from models.numerics import rk4_integrate
from models.validation import (
    check_initial_conditions,
    check_population,
    check_result_consistency,
    check_time_parameters,
    require_nonnegative,
    require_rate,
)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}

MAX_BETA = 10.0
MAX_GAMMA = 1.0


class SIRModel:
    """Deterministic SIR model. ``R0`` in the config is the initial recovered count."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        self.N = check_population(cfg["N"])
        self.beta = require_rate("transmission rate beta", cfg["beta"], MAX_BETA)
        self.gamma = require_rate("recovery rate gamma", cfg["gamma"], MAX_GAMMA)
        if self.gamma == 0:
            raise ValueError(
                "invalid recovery rate gamma=0: basic reproduction number R0 = beta/gamma "
                "is undefined (division by zero); gamma must be greater than 0"
            )
        self.S0 = require_nonnegative("initial susceptible count S0", cfg["S0"])
        self.I0 = require_nonnegative("initial infectious count I0", cfg["I0"])
        self.R0 = require_nonnegative("initial recovered count R0", cfg["R0"])
        check_initial_conditions(self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0})
        self.days, self.dt = check_time_parameters(cfg["days"], cfg["dt"])

    @property
    def basic_reproduction_number(self):
        """Basic reproduction number R0 = beta / gamma (gamma > 0 is guaranteed)."""
        return self.beta / self.gamma

    def _derivative(self, t, y):
        """Right-hand side of the SIR equations."""
        S, I, R = y
        new_infections = self.beta * S * I / self.N
        recoveries = self.gamma * I
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self):
        """Run the simulation.

        Returns
        -------
        dict
            "time", "S", "I", "R" arrays with one value per day (day 0 .. days).
        """
        traj = rk4_integrate(self._derivative, [self.S0, self.I0, self.R0], self.days, self.dt)
        result = {
            "time": np.arange(self.days + 1),
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
            "R": traj[:, 2].copy(),
        }
        for issue in check_result_consistency(result, self.N, ["S", "I", "R"]):
            logger.warning("SIR result consistency: %s", issue)
        return result
