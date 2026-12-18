"""Susceptible-Exposed-Infectious-Recovered (SEIR) model."""

import numpy as np

from models.ode_utils import rk4_integrate, validate_time_settings
from validation import (check_compartment_total, check_consistency,
                        check_nonnegative, check_positive)

DEFAULT_CONFIG = {
    "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1,
    "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 0.1,
}


class SEIRModel:
    """SEIR model.

    dS/dt = -beta * S * I / N
    dE/dt =  beta * S * I / N - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

    If ``S0`` is not given it defaults to N - E0 - I0 - R0
    (N=10000, S0=N-1, E0=0, I0=1, R0=0 with the PRD defaults).
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.E0 = check_nonnegative("E0", cfg["E0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.R0 = check_nonnegative("R0", cfg["R0"])
        if "S0" in (config or {}):
            self.S0 = check_nonnegative("S0", cfg["S0"])
        else:
            self.S0 = self.N - self.E0 - self.I0 - self.R0
        self.days, self.dt = validate_time_settings(cfg["days"], cfg["dt"])
        check_compartment_total(
            self.N,
            {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0},
        )

    def basic_reproduction_number(self):
        """Basic reproduction number R0 = beta / gamma."""
        return self.beta / self.gamma

    def _rhs(self, y):
        s, e, i, _ = y
        infection = self.beta * s * i / self.N
        return np.array([
            -infection,
            infection - self.sigma * e,
            self.sigma * e - self.gamma * i,
            self.gamma * i,
        ])

    def run_simulation(self):
        """Simulate the SEIR model.

        Returns:
            dict with "S", "E", "I", "R", "time" (one value per day, day
            0..days) and "R0_basic" (float, beta / gamma).
        """
        traj = rk4_integrate(
            self._rhs,
            [self.S0, self.E0, self.I0, self.R0],
            self.days,
            self.dt,
        )
        result = {
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "time": np.arange(self.days + 1),
            "R0_basic": float(self.basic_reproduction_number()),
        }
        check_consistency(
            self.N,
            {k: result[k] for k in ("S", "E", "I", "R")},
        )
        return result
