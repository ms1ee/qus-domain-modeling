"""Susceptible-Exposed-Infectious-Recovered (SEIR) model."""

from __future__ import annotations

import numpy as np

from config import DEFAULT_SEIR_CONFIG, merge_config
from models.numerics import rk4_integrate
from validation import (
    check_conservation,
    check_days,
    check_initial_conditions,
    check_non_negative,
    check_positive,
)


class SEIRModel:
    """Deterministic SEIR model.

    dS/dt = -beta * S * I / N
    dE/dt =  beta * S * I / N - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

    With config=None the PRD parameters are used: N=10000, S0=N-1, E0=0, I0=1, R0=0.
    """

    def __init__(self, config: dict | None = None):
        user_config = config if config is not None else {}
        cfg = merge_config(DEFAULT_SEIR_CONFIG, config)
        if "S0" not in user_config:
            cfg["S0"] = cfg["N"] - cfg["E0"] - cfg["I0"] - cfg["R0"]
        self.config = cfg
        for key, value in cfg.items():
            setattr(self, key, value)
        self._validate()

    def _validate(self) -> None:
        """Check parameter validity; raises ValueError on problems."""
        self.N = check_positive("N", self.N)
        self.beta = check_non_negative("beta", self.beta)
        self.sigma = check_positive("sigma", self.sigma)
        self.gamma = check_positive("gamma", self.gamma)
        self.S0 = check_non_negative("S0", self.S0)
        self.E0 = check_non_negative("E0", self.E0)
        self.I0 = check_non_negative("I0", self.I0)
        self.R0 = check_non_negative("R0", self.R0)
        self.days = check_days(self.days)
        self.dt = check_positive("dt", self.dt)
        check_initial_conditions(
            self.N, {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0}
        )

    def run_simulation(self) -> dict:
        """Integrate the model.

        Returns
        -------
        dict
            "S", "E", "I", "R", "time" daily arrays and "R0_basic" (= beta / gamma).
        """
        self._validate()

        def derivative(state: np.ndarray) -> np.ndarray:
            s, e, i, _ = state
            infection = self.beta * s * i / self.N
            return np.array(
                [
                    -infection,
                    infection - self.sigma * e,
                    self.sigma * e - self.gamma * i,
                    self.gamma * i,
                ]
            )

        trajectory = rk4_integrate(
            derivative, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt
        )
        check_conservation(
            "SEIR", trajectory, self.S0 + self.E0 + self.I0 + self.R0
        )
        return {
            "S": trajectory[:, 0].copy(),
            "E": trajectory[:, 1].copy(),
            "I": trajectory[:, 2].copy(),
            "R": trajectory[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.beta) / float(self.gamma),
        }
