"""Susceptible-Infectious (SI) epidemic model.

Equations (contact rate r, per day):
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

import logging

import numpy as np

from models.numerics import integrate_rk4
from models.validation import ParameterValidator, check_result_consistency

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


class SIModel:
    """SI model integrated with a fixed-step Runge-Kutta scheme."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        ParameterValidator().check(
            cfg["N"],
            {"S0": cfg["S0"], "I0": cfg["I0"]},
            {"beta": cfg["beta"], "r": cfg["r"]},
            cfg["days"],
            cfg["dt"],
        )
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.r = float(cfg["r"])
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])

    def _derivatives(self, y):
        """Right-hand side of the SI equations."""
        s, i = y
        infection = self.beta * self.r * s * i / self.N
        return np.array([-infection, infection])

    def run_simulation(self):
        """Run the simulation and return daily arrays for S and I."""
        traj = integrate_rk4(self._derivatives, [self.S0, self.I0], self.days, self.dt)
        result = {"S": traj[:, 0].copy(), "I": traj[:, 1].copy()}
        for issue in check_result_consistency(result, self.N):
            logger.warning("SI consistency check: %s", issue)
        return result
