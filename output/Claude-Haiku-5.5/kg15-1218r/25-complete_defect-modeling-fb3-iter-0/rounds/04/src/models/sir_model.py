"""Susceptible-Infectious-Recovered (SIR) model.

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

The basic reproduction number is R0 = beta / gamma.
"""

import logging
import time

import numpy as np

from .numerics import (check_closed_population, check_nonnegative,
                       check_positive, check_time_settings, rk4_integrate)

LOGGER = logging.getLogger(__name__)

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


class SIRModel:
    """SIR epidemic model integrated with RK4.

    The config key ``R0`` denotes the initial number of recovered individuals.
    The basic reproduction number is exposed as
    :attr:`basic_reproduction_number`.
    """

    def __init__(self, config=None):
        user_config = dict(config or {})
        cfg = {**DEFAULT_CONFIG, **user_config}
        if "S0" not in user_config:
            cfg["S0"] = cfg["N"] - cfg["I0"] - cfg["R0"]
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.S0 = check_nonnegative("S0", cfg["S0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.R0 = check_nonnegative("R0", cfg["R0"])
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])
        check_closed_population(self.N, [self.S0, self.I0, self.R0])
        self.last_run_seconds = 0.0

    @property
    def basic_reproduction_number(self):
        """Basic reproduction number R0 = beta / gamma."""
        return self.beta / self.gamma

    def _rhs(self, y):
        """Right-hand side of the SIR equations."""
        susceptible, infectious, _recovered = y
        infection = self.beta * susceptible * infectious / self.N
        return np.array([
            -infection,
            infection - self.gamma * infectious,
            self.gamma * infectious,
        ])

    def run_simulation(self):
        """Run the simulation.

        Returns
        -------
        dict
            ``"S"``, ``"I"``, ``"R"`` arrays with one value per day, plus
            ``"time"`` with the day index.
        """
        start = time.perf_counter()
        traj = rk4_integrate(self._rhs, [self.S0, self.I0, self.R0],
                             self.days, self.dt)
        traj = np.clip(traj, 0.0, None)
        drift = np.max(np.abs(traj.sum(axis=1) - self.N))
        if drift > 1e-6 * self.N:
            LOGGER.warning("SIR total population drift %.6g", drift)
        self.last_run_seconds = time.perf_counter() - start
        return {
            "time": np.arange(self.days + 1),
            "S": traj[:, 0],
            "I": traj[:, 1],
            "R": traj[:, 2],
        }
