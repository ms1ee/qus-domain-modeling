"""Susceptible-Infectious-Recovered (SIR) model.

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

The basic reproduction number is R0 = beta / gamma.
"""

from __future__ import annotations

import numpy as np

from models.ode_utils import rk4_integrate
from validation import (check_compartments, check_days, check_dt,
                        check_nonnegative, check_positive, merge_config)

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
    """SIR model with RK4 integration and parameter validation.

    Config key ``R0`` is the *initial recovered count*; the basic reproduction
    number is exposed as :attr:`R0` (= beta / gamma) for convenience, following
    the PRD notation.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        # A zero recovery rate makes R0 undefined; it is rejected explicitly.
        self.gamma = check_positive("gamma (recovery rate)", cfg["gamma"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.initial_recovered = check_nonnegative("R0 (initial recovered)", cfg["R0"])
        if cfg.get("S0") is None:
            self.S0 = self.N - self.I0 - self.initial_recovered
        else:
            self.S0 = check_nonnegative("S0", cfg["S0"])
        check_compartments(self.N, S=self.S0, I=self.I0, R=self.initial_recovered)
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])

    @property
    def R0(self) -> float:
        """Basic reproduction number beta / gamma."""
        return self.beta / self.gamma

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        s, i, _ = y
        infection = self.beta * s * i / self.N
        recovery = self.gamma * i
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self) -> dict:
        """Run the simulation; returns ``time``, ``S``, ``I``, ``R`` arrays."""
        traj = rk4_integrate(self._rhs,
                             [self.S0, self.I0, self.initial_recovered],
                             self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": traj[:, 0],
            "I": traj[:, 1],
            "R": traj[:, 2],
        }
