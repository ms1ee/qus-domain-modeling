"""Susceptible-Infectious-Recovered (SIR) model with parameter validation."""

import logging

import numpy as np

from config import SIR_CONFIG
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


class SIRModel:
    """SIR model: dS = -beta*S*I/N, dI = beta*S*I/N - gamma*I, dR = gamma*I.

    Setting ``gamma = 0`` is valid and turns the model into the SI model; the
    basic reproduction number is then reported as infinity with a log message.
    """

    def __init__(self, config=None):
        cfg = merge_config(SIR_CONFIG, config)
        self.N = check_population(cfg["N"])
        self.beta = check_rate("beta", cfg["beta"])
        self.gamma = check_rate("gamma", cfg["gamma"], upper=1.0)
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.R0_init = check_nonnegative("R0", cfg["R0"])
        s0 = cfg["S0"] if cfg["S0"] is not None else self.N - self.I0 - self.R0_init
        self.S0 = check_nonnegative("S0", s0)
        check_initial_conditions(self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0_init})
        self.days, self.dt = check_time_parameters(cfg["days"], cfg["dt"])
        self.basic_reproduction_number = self._compute_r0()

    def _compute_r0(self):
        """Compute R0 = beta / gamma, guarding against division by zero."""
        if self.gamma == 0:
            logger.warning("gamma=0: recovery is disabled; the model reduces to SI and "
                           "R0 = beta/gamma is undefined (reported as inf).")
            return float("inf")
        return self.beta / self.gamma

    def _rhs(self, y):
        """Right-hand side of the SIR ODE system."""
        susceptible, infected, _ = y
        new_infections = self.beta * susceptible * infected / self.N
        return np.array([-new_infections, new_infections - self.gamma * infected,
                         self.gamma * infected])

    def run_simulation(self):
        """Run the simulation and return daily arrays for S, I, R and time."""
        traj = integrate_rk4(self._rhs, [self.S0, self.I0, self.R0_init], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": traj[:, 0],
            "I": traj[:, 1],
            "R": traj[:, 2],
        }
