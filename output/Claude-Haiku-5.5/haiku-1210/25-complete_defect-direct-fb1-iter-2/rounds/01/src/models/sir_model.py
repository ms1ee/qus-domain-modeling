"""Susceptible-Infectious-Recovered (SIR) model."""

import numpy as np

from models.ode_utils import rk4_integrate, validate_time_settings
from validation import (check_compartment_total, check_consistency,
                        check_nonnegative, check_positive)

DEFAULT_CONFIG = {
    "N": 10000, "beta": 0.05, "gamma": 0.1, "I0": 1,
    "R0": 0, "days": 100, "dt": 0.1,
}


class SIRModel:
    """SIR model.

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

    The config key ``R0`` is the initial recovered count; the basic
    reproduction number is available via :meth:`basic_reproduction_number`.
    If ``S0`` is not given it defaults to N - I0 - R0.
    """

    def __init__(self, config=None):
        user = config or {}
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user)
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.R0 = check_nonnegative("R0", cfg["R0"])
        if "S0" in user:
            self.S0 = check_nonnegative("S0", user["S0"])
        else:
            self.S0 = self.N - self.I0 - self.R0
        self.days, self.dt = validate_time_settings(cfg["days"], cfg["dt"])
        check_compartment_total(
            self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0}
        )

    def basic_reproduction_number(self):
        """Basic reproduction number R0 = beta / gamma."""
        return self.beta / self.gamma

    def _rhs(self, y):
        s, i, _ = y
        infection = self.beta * s * i / self.N
        recovery = self.gamma * i
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self):
        """Simulate the SIR model.

        Returns:
            dict with "S", "I", "R" (one value per day, day 0..days) and "time".
        """
        traj = rk4_integrate(
            self._rhs, [self.S0, self.I0, self.R0], self.days, self.dt
        )
        result = {
            "S": traj[:, 0],
            "I": traj[:, 1],
            "R": traj[:, 2],
            "time": np.arange(self.days + 1),
        }
        check_consistency(
            self.N, {"S": result["S"], "I": result["I"], "R": result["R"]}
        )
        return result
