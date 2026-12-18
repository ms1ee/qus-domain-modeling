"""Susceptible-Infectious-Recovered (SIR) epidemic model."""

import numpy as np

from .base import (
    check_compartments,
    check_days,
    check_non_negative,
    check_number,
    check_positive,
    check_time_step,
    merge_config,
    rk4_integrate,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """SIR model with mass-action incidence ``beta * S * I / N``.

    Config keys: N, beta, gamma, S0, I0, R0, days, dt.
    ``R0`` in the config is the *initial number of recovered individuals*.
    The basic reproduction number is available as
    ``basic_reproduction_number = beta / gamma``.
    """

    model_type = "SIR"

    def __init__(self, config=None):
        user_cfg = merge_config({}, config)
        cfg = merge_config(DEFAULT_CONFIG, user_cfg)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        gamma = check_number("gamma", cfg["gamma"])
        if gamma == 0:
            raise ValueError(
                "gamma must be positive: a zero recovery rate makes "
                "R0 = beta/gamma undefined"
            )
        self.gamma = check_positive("gamma", gamma)
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.R0 = check_non_negative("R0", cfg["R0"])
        self.S0 = check_non_negative(
            "S0", user_cfg.get("S0", self.N - self.I0 - self.R0)
        )
        check_compartments(
            self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0}
        )
        self.days = check_days(cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        self.basic_reproduction_number = self.beta / self.gamma

    def _derivative(self, y):
        """Right-hand side of the SIR system for ``y = [S, I, R]``."""
        s_val, i_val, _ = y
        infection = self.beta * s_val * i_val / self.N
        recovery = self.gamma * i_val
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self):
        """Integrate the model.

        Returns
        -------
        dict
            ``"S"``, ``"I"``, ``"R"`` and ``"time"`` as numpy arrays with
            one value per day from day 0 to day ``days`` inclusive.
        """
        arr = rk4_integrate(
            self._derivative,
            [self.S0, self.I0, self.R0],
            self.days,
            self.dt,
        )
        return {
            "S": arr[:, 0].copy(),
            "I": arr[:, 1].copy(),
            "R": arr[:, 2].copy(),
            "time": np.arange(self.days + 1, dtype=float),
        }
