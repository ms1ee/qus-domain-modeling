"""SIR (Susceptible-Infectious-Recovered) epidemic model."""

import logging
import math

import numpy as np

from models.numerics import (
    check_number,
    check_population,
    check_time_settings,
    rk4_integrate,
)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


class SIRModel:
    """Deterministic SIR model integrated with RK4.

    The config key ``R0`` is the initial number of recovered individuals,
    not the basic reproduction number (see ``basic_reproduction_number``).
    """

    def __init__(self, config=None):
        """Create the model.

        A zero recovery rate is accepted with a warning (R0 becomes infinite);
        negative rates or inconsistent initial counts raise ValueError.
        """
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        self.N = check_number("N", cfg["N"], minimum=0, strict=True)
        self.beta = check_number("transmission rate beta", cfg["beta"], minimum=0)
        self.gamma = check_number("recovery rate gamma", cfg["gamma"], minimum=0)
        if self.gamma == 0.0:
            logger.warning(
                "recovery rate gamma is zero: infected individuals never recover "
                "and the basic reproduction number is infinite"
            )
        self.I0 = check_number("I0", cfg["I0"], minimum=0)
        self.R0 = check_number("R0 (initial recovered)", cfg["R0"], minimum=0)
        if cfg["S0"] is None:
            self.S0 = self.N - self.I0 - self.R0
        else:
            self.S0 = check_number("S0", cfg["S0"], minimum=0)
        check_population(self.N, self.S0, self.I0, self.R0)
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])
        self.S = None
        self.I = None
        self.R = None

    def basic_reproduction_number(self):
        """Return R0 = beta / gamma (infinite when gamma is zero)."""
        if self.gamma == 0.0:
            return math.inf
        return self.beta / self.gamma

    def _deriv(self, t, y):
        """Right-hand side of the SIR system."""
        S, I, _ = y
        new_infections = self.beta * S * I / self.N
        recoveries = self.gamma * I
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with keys "S", "I", "R" (arrays, one value per day).
        """
        traj = rk4_integrate(
            self._deriv, [self.S0, self.I0, self.R0], self.days, self.dt
        )
        self.S = traj[:, 0]
        self.I = traj[:, 1]
        self.R = traj[:, 2]
        return {"S": self.S, "I": self.I, "R": self.R}
