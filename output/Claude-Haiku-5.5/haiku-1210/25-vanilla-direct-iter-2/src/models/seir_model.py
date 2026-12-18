"""SEIR (Susceptible-Exposed-Infectious-Recovered) epidemic model.

Force of infection = beta * r * I / N (beta: per-contact transmission
probability, r: contact rate). Equations (per day):
    dS/dt = -beta*r*S*I/N
    dE/dt =  beta*r*S*I/N - sigma*E
    dI/dt =  sigma*E - gamma*I
    dR/dt =  gamma*I
Basic reproduction number: R0 = beta * r / gamma.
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
)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": None,   # None -> N - E0 - I0 - R0 (PRD: S0 = N - 1)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
}


class SEIRModel:
    """Deterministic SEIR model with contact rate r."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        self.N = check_population(cfg["N"])
        self.beta = require_nonnegative("transmission rate beta", cfg["beta"])
        self.sigma = require_nonnegative("incubation-to-infection rate sigma", cfg["sigma"])
        self.gamma = require_nonnegative("recovery rate gamma", cfg["gamma"])
        self.r = require_nonnegative("contact rate r", cfg["r"])
        if self.gamma == 0:
            raise ValueError(
                "invalid recovery rate gamma=0: basic reproduction number R0 = beta*r/gamma "
                "is undefined (division by zero); gamma must be greater than 0"
            )
        self.E0 = require_nonnegative("initial exposed count E0", cfg["E0"])
        self.I0 = require_nonnegative("initial infectious count I0", cfg["I0"])
        self.R0 = require_nonnegative("initial recovered count R0", cfg["R0"])
        if cfg["S0"] is None:
            self.S0 = self.N - self.E0 - self.I0 - self.R0
        else:
            self.S0 = require_nonnegative("initial susceptible count S0", cfg["S0"])
        check_initial_conditions(
            self.N, {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0}
        )
        self.days, self.dt = check_time_parameters(cfg["days"], cfg["dt"])

    def _derivative(self, t, y):
        """Right-hand side of the SEIR equations."""
        S, E, I, R = y
        new_exposed = self.beta * self.r * S * I / self.N
        return np.array([
            -new_exposed,
            new_exposed - self.sigma * E,
            self.sigma * E - self.gamma * I,
            self.gamma * I,
        ])

    @property
    def R0_basic(self):
        """Basic reproduction number beta * r / gamma."""
        return self.beta * self.r / self.gamma

    def run_simulation(self):
        """Run the simulation.

        Returns
        -------
        dict
            "time", "S", "E", "I", "R" daily arrays and "R0_basic" (float).
        """
        traj = rk4_integrate(
            self._derivative, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt
        )
        result = {
            "time": np.arange(self.days + 1),
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "R0_basic": float(self.R0_basic),
        }
        for issue in check_result_consistency(result, self.N, ["S", "E", "I", "R"]):
            logger.warning("SEIR result consistency: %s", issue)
        return result
