"""Susceptible-Infectious-Recovered (SIR) model."""

from __future__ import annotations

import numpy as np

from config import DEFAULT_SIR_CONFIG, merge_config
from models.numerics import rk4_integrate
from validation import (
    check_conservation,
    check_days,
    check_initial_conditions,
    check_non_negative,
    check_positive,
)


class SIRModel:
    """Deterministic SIR model with frequency-dependent transmission.

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

    Config keys: N, beta, gamma, S0, I0, R0 (initial recovered count), days, dt.
    """

    def __init__(self, config: dict | None = None):
        user_config = config if config is not None else {}
        cfg = merge_config(DEFAULT_SIR_CONFIG, config)
        if "S0" not in user_config:
            cfg["S0"] = cfg["N"] - cfg["I0"] - cfg["R0"]
        self.config = cfg
        for key, value in cfg.items():
            setattr(self, key, value)
        self._validate()

    def _validate(self) -> None:
        """Check parameter validity; raises ValueError on problems."""
        self.N = check_positive("N", self.N)
        self.beta = check_non_negative("beta", self.beta)
        self.gamma = check_positive("gamma", self.gamma)
        self.S0 = check_non_negative("S0", self.S0)
        self.I0 = check_non_negative("I0", self.I0)
        self.R0 = check_non_negative("R0", self.R0)
        self.days = check_days(self.days)
        self.dt = check_positive("dt", self.dt)
        check_initial_conditions(self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0})

    @property
    def basic_reproduction_number(self) -> float:
        """Basic reproduction number R0 = beta / gamma."""
        return float(self.beta) / float(self.gamma)

    def run_simulation(self) -> dict:
        """Integrate the model and return daily arrays for "S", "I" and "R"."""
        self._validate()

        def derivative(state: np.ndarray) -> np.ndarray:
            s, i, _ = state
            new_infections = self.beta * s * i / self.N
            return np.array([-new_infections, new_infections - self.gamma * i, self.gamma * i])

        trajectory = rk4_integrate(
            derivative, [self.S0, self.I0, self.R0], self.days, self.dt
        )
        check_conservation("SIR", trajectory, self.S0 + self.I0 + self.R0)
        return {
            "S": trajectory[:, 0].copy(),
            "I": trajectory[:, 1].copy(),
            "R": trajectory[:, 2].copy(),
        }
