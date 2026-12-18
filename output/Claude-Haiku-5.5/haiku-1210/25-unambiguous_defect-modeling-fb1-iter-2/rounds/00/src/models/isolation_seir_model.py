"""Seven-compartment SEIR model with isolation and hospitalisation.

Compartments: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospital treatment), R.

Transitions (all per-day rates):
  S  -> E   : beta * S * I / N      (infection)
  S  -> Sq  : q * S                 (isolation of susceptibles)
  Sq -> S   : lambda_val * Sq       (release from isolation)
  E  -> I   : sigma * E             (onset of infectiousness)
  E  -> Eq  : alpha * E             (isolation of exposed)
  Eq -> H   : deltaH * Eq           (hospital referral of isolated exposed)
  I  -> H   : deltaI * I            (hospitalisation)
  I  -> R   : gamma * I             (recovery)
  H  -> R   : gammaI * H            (recovery in hospital)

A rate of 0 disables the corresponding transition.
"""

from __future__ import annotations

import logging
from typing import Dict, Optional

import numpy as np

from models.common import integrate_fixed_step
from validation import (
    check_mass_conservation,
    require_non_negative,
    require_population_split,
    require_positive,
    require_time_settings,
)

LOGGER = logging.getLogger(__name__)

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")

DEFAULT_CONFIG = {
    "N": 10000.0,
    "beta": 0.5,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.02,
    "alpha": 0.2,
    "S0": 9999.0,
    "E0": 0.0,
    "I0": 1.0,
    "Sq0": 0.0,
    "Eq0": 0.0,
    "H0": 0.0,
    "R0": 0.0,
    "days": 70,
    "dt": 0.1,
}


class IsolationSEIRModel:
    """SEIR model extended with isolation (Sq, Eq) and hospital (H) states."""

    def __init__(self, config: Optional[Dict] = None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.sigma = require_non_negative("sigma", cfg["sigma"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.q = require_non_negative("q", cfg["q"])
        self.deltaI = require_non_negative("deltaI", cfg["deltaI"])
        self.gammaI = require_non_negative("gammaI", cfg["gammaI"])
        self.lambda_val = require_non_negative("lambda_val", cfg["lambda_val"])
        self.deltaH = require_non_negative("deltaH", cfg["deltaH"])
        self.alpha = require_non_negative("alpha", cfg["alpha"])
        initial = require_population_split(
            self.N,
            {
                "S0": cfg["S0"],
                "E0": cfg["E0"],
                "I0": cfg["I0"],
                "Sq0": cfg["Sq0"],
                "Eq0": cfg["Eq0"],
                "H0": cfg["H0"],
                "R0": cfg["R0"],
            },
        )
        self.initial_state = np.array(
            [initial[k] for k in ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")],
            dtype=float,
        )
        self.days, self.dt = require_time_settings(cfg["days"], cfg["dt"])
        self.S: Optional[np.ndarray] = None
        self.E: Optional[np.ndarray] = None
        self.I: Optional[np.ndarray] = None
        self.Sq: Optional[np.ndarray] = None
        self.Eq: Optional[np.ndarray] = None
        self.H: Optional[np.ndarray] = None
        self.R: Optional[np.ndarray] = None
        self.time: Optional[np.ndarray] = None

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-compartment system."""
        s, e, i, sq, eq, h, r = y
        infection = self.beta * s * i / self.N
        to_sq = self.q * s
        from_sq = self.lambda_val * sq
        progression = self.sigma * e
        to_eq = self.alpha * e
        eq_to_h = self.deltaH * eq
        hospitalisation = self.deltaI * i
        recovery_i = self.gamma * i
        recovery_h = self.gammaI * h
        d_s = -infection - to_sq + from_sq
        d_e = infection - progression - to_eq
        d_i = progression - hospitalisation - recovery_i
        d_sq = to_sq - from_sq
        d_eq = to_eq - eq_to_h
        d_h = hospitalisation + eq_to_h - recovery_h
        d_r = recovery_i + recovery_h
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self) -> None:
        """Integrate the system; sets attributes S, E, I, Sq, Eq, H, R and time."""
        traj = integrate_fixed_step(self._rhs, self.initial_state, self.days, self.dt)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
        self.time = np.arange(self.days + 1, dtype=float)
        issues = check_mass_conservation(
            {name: getattr(self, name) for name in STATE_NAMES}, self.N
        )
        for issue in issues:
            LOGGER.warning("Isolation SEIR: %s", issue)
