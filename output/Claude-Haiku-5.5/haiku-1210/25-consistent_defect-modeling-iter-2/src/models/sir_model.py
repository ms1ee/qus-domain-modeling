"""Susceptible-Infectious-Recovered (SIR) epidemic model.

Equations (per day):
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

The basic reproduction number is R0 = beta / gamma. With gamma = 0 the model
reduces to the SI model and R0 is reported as infinity (no division by zero).
"""

import logging

import numpy as np

from models.numerics import integrate_rk4
from models.validation import ParameterValidator, check_result_consistency

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """SIR model with parameter validation and edge-case handling."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        # Raises ValueError with a descriptive message for invalid input.
        ParameterValidator().validate_sir(cfg)

        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.R0 = cfg["R0"]          # initial number of recovered individuals
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.basic_reproduction_number = self._compute_r0()

        if self.gamma == 0.0:
            logger.warning("gamma=0: the SIR model reduces to the SI model "
                           "(no recovery); R0 is reported as infinity")

    def _compute_r0(self):
        """Return R0 = beta / gamma without dividing by zero."""
        if self.gamma == 0.0:
            return float("inf") if self.beta > 0 else 0.0
        return self.beta / self.gamma

    def _derivatives(self, y):
        """Right-hand side of the SIR equations."""
        s, i, _ = y
        infection = self.beta * s * i / self.N
        recovery = self.gamma * i
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self):
        """Run the simulation and return daily arrays for S, I and R."""
        traj = integrate_rk4(
            self._derivatives, [self.S0, self.I0, self.R0], self.days, self.dt
        )
        result = {
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
            "R": traj[:, 2].copy(),
        }
        for issue in check_result_consistency(result, self.N):
            logger.warning("SIR consistency check: %s", issue)
        return result
