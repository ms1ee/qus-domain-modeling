"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

The core algorithm is an explicit daily (forward Euler) update:
    force  = beta * S * I / N
    S(t+1) = S(t) - force
    E(t+1) = E(t) + force - sigma * E(t)
    I(t+1) = I(t) + sigma * E(t) - gamma * I(t)
    R(t+1) = R(t) + gamma * I(t)
Sub-steps of length dt are used when dt < 1 day.
"""

from __future__ import annotations

import math
from typing import Any, Dict, Mapping, Optional

import numpy as np

from models.common import (check_number, check_population_split,
                           check_time_settings, merge_config)

# S0 = None means "S0 = N - E0 - I0 - R0", which equals N-1 for the PRD defaults.
DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": None,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
}


class SEIRModel:
    """SEIR model with mass-action incidence beta*S*I/N and explicit daily updates."""

    def __init__(self, config: Optional[Mapping[str, Any]] = None) -> None:
        """Create the model and validate its parameters.

        Raises:
            ValueError: on invalid parameters or inconsistent initial values.
        """
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_number("N", cfg["N"], minimum=0, strict=True)
        self.beta = check_number("beta", cfg["beta"], minimum=0)
        self.sigma = check_number("sigma", cfg["sigma"], minimum=0)
        self.gamma = check_number("gamma", cfg["gamma"], minimum=0, strict=True)
        self.E0 = check_number("E0", cfg["E0"], minimum=0)
        self.I0 = check_number("I0", cfg["I0"], minimum=0)
        self.R0 = check_number("R0", cfg["R0"], minimum=0)
        if cfg["S0"] is None:
            self.S0 = self.N - self.E0 - self.I0 - self.R0
        else:
            self.S0 = check_number("S0", cfg["S0"], minimum=0)
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])
        check_population_split(self.N, {"S0": self.S0, "E0": self.E0,
                                        "I0": self.I0, "R0": self.R0})
        self.basic_reproduction_number = self.beta / self.gamma
        self.S: Optional[np.ndarray] = None
        self.E: Optional[np.ndarray] = None
        self.I: Optional[np.ndarray] = None
        self.R: Optional[np.ndarray] = None

    def _derivative(self, y: np.ndarray) -> np.ndarray:
        """Per-day change of the four compartments at state ``y``."""
        s, e, i, r = y
        force = self.beta * s * i / self.N
        return np.array([
            -force,
            force - self.sigma * e,
            self.sigma * e - self.gamma * i,
            self.gamma * i,
        ])

    def _euler_trajectory(self) -> np.ndarray:
        """Forward-Euler trajectory sampled at every whole day (shape days+1 x 4)."""
        h = float(self.dt)
        n_steps = int(math.ceil(self.days / h - 1e-9))
        state = np.array([self.S0, self.E0, self.I0, self.R0], dtype=float)
        states = np.empty((n_steps + 1, 4))
        states[0] = state
        for k in range(n_steps):
            state = np.maximum(state + h * self._derivative(state), 0.0)
            if not np.all(np.isfinite(state)):
                raise RuntimeError("SEIR integration diverged; reduce dt")
            states[k + 1] = state
        sample = np.minimum(np.rint(np.arange(self.days + 1) / h).astype(int), n_steps)
        return states[sample]

    def run_simulation(self) -> Dict[str, Any]:
        """Run the daily update and return S, E, I, R, the day axis and the basic R0."""
        traj = self._euler_trajectory()
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.R = traj[:, 3].copy()
        return {
            "S": self.S.copy(),
            "E": self.E.copy(),
            "I": self.I.copy(),
            "R": self.R.copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
