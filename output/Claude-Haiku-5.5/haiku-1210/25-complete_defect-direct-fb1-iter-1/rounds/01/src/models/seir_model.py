"""SEIR (Susceptible-Exposed-Infectious-Recovered) epidemic model.

An optional ``latent_infectivity`` parameter (0 by default) lets exposed
individuals transmit with a fraction of the infectiousness of infectious
individuals; it is used for the latent-period comparison study.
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
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "latent_infectivity": 0.0,
}


class SEIRModel:
    """SEIR model with optional infectiousness during the incubation period."""

    def __init__(self, config: dict | None = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        explicit_s0 = config is not None and "S0" in config
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.E0 = check_nonnegative("E0", cfg["E0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.R0 = check_nonnegative("R0", cfg["R0"])
        self.latent_infectivity = check_nonnegative(
            "latent_infectivity", cfg["latent_infectivity"]
        )
        if explicit_s0:
            self.S0 = check_nonnegative("S0", config["S0"])
        else:
            self.S0 = self.N - self.E0 - self.I0 - self.R0
        self.days = check_days(cfg["days"])
        self.steps_per_day = check_dt(cfg["dt"])
        self.dt = float(cfg["dt"])
        check_compartments(
            self.N,
            {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0},
        )
        self.R0_basic = self.beta / self.gamma
        self.config = dict(cfg, S0=self.S0)

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SEIR equations."""
        s, e, i, r = y
        force = self.beta * s * (i + self.latent_infectivity * e) / self.N
        return np.array(
            [
                -force,
                force - self.sigma * e,
                self.sigma * e - self.gamma * i,
                self.gamma * i,
            ]
        )

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns
        -------
        dict
            "time", "S", "E", "I", "R" arrays (one value per day 0..days) and
            "R0_basic" (beta/gamma).
        """
        states = integrate_euler(
            self._rhs,
            [self.S0, self.E0, self.I0, self.R0],
            self.days,
            self.steps_per_day,
        )
        return {
            "time": np.arange(self.days + 1),
            "S": states[:, 0],
            "E": states[:, 1],
            "I": states[:, 2],
            "R": states[:, 3],
            "R0_basic": self.R0_basic,
        }
