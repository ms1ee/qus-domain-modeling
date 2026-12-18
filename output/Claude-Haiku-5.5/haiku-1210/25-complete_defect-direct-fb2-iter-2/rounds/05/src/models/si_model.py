"""Susceptible-Infectious (SI) model."""

from __future__ import annotations

import numpy as np

from config import DEFAULT_SI_CONFIG, merge_config
from models.numerics import rk4_integrate
from validation import (
    check_conservation,
    check_days,
    check_initial_conditions,
    check_non_negative,
    check_positive,
)


class SIModel:
    """Deterministic SI model.

    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N

    Config keys: N, beta, r, S0, I0, days, dt.
    """

    def __init__(self, config: dict | None = None):
        user_config = config if config is not None else {}
        cfg = merge_config(DEFAULT_SI_CONFIG, config)
        if "S0" not in user_config:
            cfg["S0"] = cfg["N"] - cfg["I0"]
        self.config = cfg
        for key, value in cfg.items():
            setattr(self, key, value)
        self._validate()

    def _validate(self) -> None:
        """Check parameter validity; raises ValueError on problems."""
        self.N = check_positive("N", self.N)
        self.beta = check_non_negative("beta", self.beta)
        self.r = check_non_negative("r", self.r)
        self.S0 = check_non_negative("S0", self.S0)
        self.I0 = check_non_negative("I0", self.I0)
        self.days = check_days(self.days)
        self.dt = check_positive("dt", self.dt)
        check_initial_conditions(self.N, {"S0": self.S0, "I0": self.I0})

    def run_simulation(self) -> dict:
        """Integrate the model and return daily arrays for keys "S" and "I"."""
        self._validate()
        contact_rate = self.beta * self.r

        def derivative(state: np.ndarray) -> np.ndarray:
            s, i = state
            new_infections = contact_rate * s * i / self.N
            return np.array([-new_infections, new_infections])

        trajectory = rk4_integrate(derivative, [self.S0, self.I0], self.days, self.dt)
        check_conservation("SI", trajectory, self.S0 + self.I0)
        return {"S": trajectory[:, 0].copy(), "I": trajectory[:, 1].copy()}
