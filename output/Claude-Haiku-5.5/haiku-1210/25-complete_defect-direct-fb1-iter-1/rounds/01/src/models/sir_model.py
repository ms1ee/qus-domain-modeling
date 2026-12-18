"""SIR (Susceptible-Infectious-Recovered) epidemic model."""

from __future__ import annotations

import numpy as np

from models.integrators import integrate_euler
from validation import (
    check_compartments,
    check_days,
    check_dt,
    check_nonnegative,
    check_positive,
    merge_config,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


class SIRModel:
    """Classic SIR model.

    The ``R0`` configuration key is the initial number of recovered
    individuals. The basic reproduction number beta/gamma is exposed as
    ``basic_reproduction_number``.
    """

    def __init__(self, config: dict | None = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        explicit_s0 = config is not None and "S0" in config
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.R0 = check_nonnegative("R0", cfg["R0"])
        if explicit_s0:
            self.S0 = check_nonnegative("S0", config["S0"])
        else:
            self.S0 = self.N - self.I0 - self.R0
        self.days = check_days(cfg["days"])
        self.steps_per_day = check_dt(cfg["dt"])
        self.dt = float(cfg["dt"])
        check_compartments(self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0})
        self.basic_reproduction_number = self.beta / self.gamma
        self.config = dict(cfg, S0=self.S0)

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SIR equations."""
        s, i, r = y
        infection = self.beta * s * i / self.N
        return np.array([-infection, infection - self.gamma * i, self.gamma * i])

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns
        -------
        dict
            "time", "S", "I", "R" arrays (one value per day 0..days) and
            "R0_basic" (beta/gamma).
        """
        states = integrate_euler(
            self._rhs,
            [self.S0, self.I0, self.R0],
            self.days,
            self.steps_per_day,
        )
        return {
            "time": np.arange(self.days + 1),
            "S": states[:, 0],
            "I": states[:, 1],
            "R": states[:, 2],
            "R0_basic": self.basic_reproduction_number,
        }
