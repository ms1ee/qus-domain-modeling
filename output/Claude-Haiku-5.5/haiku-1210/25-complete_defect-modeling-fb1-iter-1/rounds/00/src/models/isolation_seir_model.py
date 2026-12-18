"""Improved SEIR model with isolation of susceptible, exposed and hospitalised states."""

from __future__ import annotations

from typing import Dict, Optional

import numpy as np

from .base import (
    as_number,
    check_population_balance,
    merge_config,
    require_days,
    require_dt,
    require_non_negative,
    require_population,
    rk4_integrate,
)

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.02,
    "deltaH": 0.05,
    "alpha": 0.05,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation and hospitalisation.

    States: S (susceptible), E (exposed), I (infectious), Sq (isolated
    susceptible), Eq (isolated exposed), H (hospitalised), R (recovered).

    Transitions (rates per day):
      S  -> E  : beta * S * I / N         (infection)
      E  -> I  : sigma * E                (end of incubation)
      I  -> R  : gamma * I                (recovery)
      S  -> Sq : q * S                    (susceptible isolation)
      Sq -> S  : lambda_val * Sq          (release from isolation)
      E  -> Eq : alpha * E                (exposed isolation)
      Eq -> R  : deltaH * Eq              (end of exposed isolation)
      I  -> H  : deltaI * I               (hospitalisation)
      H  -> R  : gammaI * H               (recovery in hospital)

    A rate of 0 disables the corresponding transition. Isolated and
    hospitalised people do not transmit the infection.
    """

    def __init__(self, config: Optional[dict] = None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_population("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.sigma = require_non_negative("sigma", cfg["sigma"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.q = require_non_negative("q", cfg["q"])
        self.delta_i = require_non_negative("deltaI", cfg["deltaI"])
        self.gamma_i = require_non_negative("gammaI", cfg["gammaI"])
        self.lambda_val = require_non_negative("lambda_val", cfg["lambda_val"])
        self.delta_h = require_non_negative("deltaH", cfg["deltaH"])
        self.alpha = require_non_negative("alpha", cfg["alpha"])
        initial_keys = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")
        initial = [require_non_negative(key, cfg[key]) for key in initial_keys]
        check_population_balance(sum(initial), self.N, "isolation SEIR initial state")
        self.initial_state = np.array(initial, dtype=float)
        self.days = require_days(cfg["days"])
        self.dt = require_dt(cfg["dt"])

        # Result arrays, filled by solve_ode().
        self.time: Optional[np.ndarray] = None
        self.S: Optional[np.ndarray] = None
        self.E: Optional[np.ndarray] = None
        self.I: Optional[np.ndarray] = None
        self.Sq: Optional[np.ndarray] = None
        self.Eq: Optional[np.ndarray] = None
        self.H: Optional[np.ndarray] = None
        self.R: Optional[np.ndarray] = None

    def _derivatives(self, y: np.ndarray) -> np.ndarray:
        s, e, i, sq, eq, h, r = y
        infection = self.beta * s * i / self.N
        e_to_i = self.sigma * e
        i_to_r = self.gamma * i
        s_to_sq = self.q * s
        sq_to_s = self.lambda_val * sq
        e_to_eq = self.alpha * e
        eq_to_r = self.delta_h * eq
        i_to_h = self.delta_i * i
        h_to_r = self.gamma_i * h
        return np.array(
            [
                -infection - s_to_sq + sq_to_s,
                infection - e_to_i - e_to_eq,
                e_to_i - i_to_r - i_to_h,
                s_to_sq - sq_to_s,
                e_to_eq - eq_to_r,
                i_to_h - h_to_r,
                i_to_r + h_to_r + eq_to_r,
            ]
        )

    def solve_ode(self) -> None:
        """Integrate the model and store daily arrays in S, E, I, Sq, Eq, H, R."""
        trajectory = rk4_integrate(self._derivatives, self.initial_state, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = trajectory[:, 0].copy()
        self.E = trajectory[:, 1].copy()
        self.I = trajectory[:, 2].copy()
        self.Sq = trajectory[:, 3].copy()
        self.Eq = trajectory[:, 4].copy()
        self.H = trajectory[:, 5].copy()
        self.R = trajectory[:, 6].copy()

    def to_dict(self) -> Dict[str, np.ndarray]:
        """Return the solved trajectories as a dictionary."""
        if self.time is None:
            raise RuntimeError("call solve_ode() before to_dict()")
        result: Dict[str, np.ndarray] = {"time": self.time}
        for name in STATE_NAMES:
            result[name] = getattr(self, name)
        return result
