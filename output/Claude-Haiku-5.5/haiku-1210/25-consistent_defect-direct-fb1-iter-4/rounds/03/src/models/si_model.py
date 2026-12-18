"""Susceptible-Infectious (SI) epidemic model.

Equations (contact rate r, transmission rate beta, total population N)::

    dS/dt = -r * beta * S * I / N
    dI/dt =  r * beta * S * I / N
"""

import numpy as np

from .numerics import rk4_integrate
from .validation import (
    as_config_dict,
    default_susceptible,
    require_initial_conditions,
    require_non_negative,
    require_population,
    require_time,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999.0,
    "I0": 1.0,
    "days": 200,
    "dt": 0.1,
}


class SIModel:
    """Deterministic SI model integrated with a fixed-step RK4 scheme."""

    def __init__(self, config=None):
        user_cfg = as_config_dict(config)
        cfg = {**DEFAULT_CONFIG, **user_cfg}
        if "S0" not in user_cfg:
            cfg["S0"] = default_susceptible(cfg["N"], cfg["I0"])
        self.config = cfg
        self.N = require_population(cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.r = require_non_negative("r", cfg["r"])
        self.S0 = require_non_negative("S0", cfg["S0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        require_initial_conditions(self.N, S0=self.S0, I0=self.I0)
        self.days, self.dt = require_time(cfg["days"], cfg["dt"])

    def _derivative(self, y):
        """Right-hand side of the SI system."""
        S, I = y
        flux = self.r * self.beta * S * I / self.N
        return np.array([-flux, flux])

    def run_simulation(self):
        """Run the simulation.

        Returns
        -------
        dict
            ``"S"`` and ``"I"`` arrays with one value per day from day 0 to ``days``.
        """
        traj = rk4_integrate(self._derivative, [self.S0, self.I0], self.days, self.dt)
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy()}
