"""Improved SEIR model with isolation and hospital treatment.

Seven compartments: S, E, I, Sq (susceptible in isolation), Eq (exposed in
isolation), H (hospital treatment) and R. Flows (rate per day):

    S  -> E   beta * S * I / N         (infection)
    S  -> Sq  q * S                    (susceptible isolation)
    Sq -> S   lambda_val * Sq          (release from isolation)
    E  -> I   sigma * E                (onset of infectiousness)
    E  -> Eq  alpha * E                (exposed isolation)
    Eq -> I   deltaH * Eq              (isolated exposed become infectious)
    I  -> H   deltaI * I               (hospitalisation)
    I  -> R   gamma * I                (recovery)
    H  -> R   gammaI * H               (recovery in hospital)

A rate of 0 disables the corresponding flow.
"""

from __future__ import annotations

from typing import Dict, Optional

import numpy as np

from .common import (
    require_non_negative,
    require_population_balance,
    require_positive,
    require_time_settings,
    rk4_integrate,
)

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")
POPULATION_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")
STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")


def without_isolation(config: Dict[str, object]) -> Dict[str, object]:
    """Return a copy of ``config`` with every isolation flow switched off."""
    updated = dict(config)
    updated["q"] = 0.0
    updated["alpha"] = 0.0
    updated["lambda_val"] = 0.0
    return updated


class IsolationSEIRModel:
    """Seven-compartment SEIR model with isolation and hospitalisation."""

    def __init__(self, config: Optional[Dict[str, object]]) -> None:
        if config is None:
            raise ValueError("configuration is required for IsolationSEIRModel")
        required = ("N",) + RATE_KEYS + POPULATION_KEYS + ("days", "dt")
        missing = [key for key in required if key not in config]
        if missing:
            raise ValueError("missing configuration keys: " + ", ".join(missing))
        self.config = dict(config)
        self.N = require_positive("N", config["N"])
        for key in RATE_KEYS:
            setattr(self, key, require_non_negative(key, config[key]))
        initial = {key: require_non_negative(key, config[key]) for key in POPULATION_KEYS}
        require_population_balance(initial, self.N)
        self.initial_state = np.array([initial[key] for key in POPULATION_KEYS], dtype=float)
        self.days, self.dt = require_time_settings(config["days"], config["dt"])
        self.time: Optional[np.ndarray] = None
        self.S: Optional[np.ndarray] = None
        self.E: Optional[np.ndarray] = None
        self.I: Optional[np.ndarray] = None
        self.Sq: Optional[np.ndarray] = None
        self.Eq: Optional[np.ndarray] = None
        self.H: Optional[np.ndarray] = None
        self.R: Optional[np.ndarray] = None

    def _rhs(self, _t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-compartment system."""
        s, e, i, sq, eq, h, _r = y
        infection = self.beta * s * i / self.N
        s_to_sq = self.q * s
        sq_to_s = self.lambda_val * sq
        e_to_i = self.sigma * e
        e_to_eq = self.alpha * e
        eq_to_i = self.deltaH * eq
        i_to_h = self.deltaI * i
        i_to_r = self.gamma * i
        h_to_r = self.gammaI * h
        return np.array([
            -infection - s_to_sq + sq_to_s,
            infection - e_to_i - e_to_eq,
            e_to_i + eq_to_i - i_to_h - i_to_r,
            s_to_sq - sq_to_s,
            e_to_eq - eq_to_i,
            i_to_h - h_to_r,
            i_to_r + h_to_r,
        ])

    def solve_ode(self) -> None:
        """Integrate the system and store daily arrays in the S...R attributes."""
        trajectory = rk4_integrate(self._rhs, self.initial_state, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = trajectory[:, 0]
        self.E = trajectory[:, 1]
        self.I = trajectory[:, 2]
        self.Sq = trajectory[:, 3]
        self.Eq = trajectory[:, 4]
        self.H = trajectory[:, 5]
        self.R = trajectory[:, 6]
