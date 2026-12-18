"""SI (Susceptible-Infectious) epidemic model.

Mass-action transmission with an effective contact rate:
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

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
    "beta": 0.01,
    "r": 10.0,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """Susceptible-Infectious model simulated with daily time steps."""

    def __init__(self, config: dict | None = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        explicit_s0 = config is not None and "S0" in config
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.r = check_nonnegative("r", cfg["r"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        # S0 defaults to the rest of the population when not given explicitly.
        if explicit_s0:
            self.S0 = check_nonnegative("S0", config["S0"])
        else:
            self.S0 = self.N - self.I0
        self.days = check_days(cfg["days"])
        self.steps_per_day = check_dt(cfg["dt"])
        self.dt = float(cfg["dt"])
        check_compartments(self.N, {"S0": self.S0, "I0": self.I0})
        self.config = dict(cfg, S0=self.S0)

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI equations."""
        s, i = y
        new_infections = self.beta * self.r * s * i / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns
        -------
        dict
            "time" (days), "S" and "I" arrays with one value per day 0..days.
        """
        states = integrate_euler(
            self._rhs, [self.S0, self.I0], self.days, self.steps_per_day
        )
        return {
            "time": np.arange(self.days + 1),
            "S": states[:, 0],
            "I": states[:, 1],
        }
