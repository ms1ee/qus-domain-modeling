"""Susceptible-Infectious (SI) model."""

import numpy as np

from models.ode_utils import rk4_integrate, validate_time_settings
from validation import (check_compartment_total, check_consistency,
                        check_nonnegative, check_positive)

DEFAULT_CONFIG = {
    "N": 10000, "beta": 0.01, "r": 10, "I0": 1,
    "days": 200, "dt": 0.1,
}


class SIModel:
    """SI model with contact rate r and transmission rate beta.

    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N

    If ``S0`` is not given it defaults to N - I0.
    """

    def __init__(self, config=None):
        user = config or {}
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user)
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.r = check_nonnegative("r", cfg["r"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        if "S0" in user:
            self.S0 = check_nonnegative("S0", user["S0"])
        else:
            self.S0 = self.N - self.I0
        self.days, self.dt = validate_time_settings(cfg["days"], cfg["dt"])
        check_compartment_total(self.N, {"S0": self.S0, "I0": self.I0})

    def _rhs(self, y):
        s, i = y
        flow = self.beta * self.r * s * i / self.N
        return np.array([-flow, flow])

    def run_simulation(self):
        """Simulate the SI model.

        Returns:
            dict with "S", "I" (one value per day, day 0..days) and "time".
        """
        traj = rk4_integrate(self._rhs, [self.S0, self.I0], self.days, self.dt)
        result = {
            "S": traj[:, 0],
            "I": traj[:, 1],
            "time": np.arange(self.days + 1),
        }
        check_consistency(self.N, {"S": result["S"], "I": result["I"]})
        return result
