"""Improved SEIR model with isolation of susceptible and exposed individuals
and hospital treatment of infectious individuals.

Seven compartments: S, E, I, Sq (susceptible in isolation), Eq (exposed in
isolation), H (hospitalised) and R. Transitions:

    S  -> E   beta*S*I/N          (infection)
    S  -> Sq  q*S                 (isolation of susceptibles)
    Sq -> S   lambda_val*Sq       (release from isolation)
    E  -> I   sigma*E             (incubation ends)
    E  -> Eq  q*E                 (isolation of exposed)
    Eq -> I   alpha*Eq            (isolated exposed become infectious)
    I  -> H   deltaI*I            (hospitalisation)
    I  -> R   gammaI*I            (recovery without hospital treatment)
    H  -> R   deltaH*H            (recovery in hospital)

A rate of 0 disables the corresponding transition.
"""

from __future__ import annotations

import numpy as np

from models.base import InfectiousDiseaseModel, integrate_daily, merge_config
from validation import (
    require_nonnegative,
    require_positive,
    require_positive_int,
    steps_per_day,
    validate_initial_conditions,
)

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    # Baseline recovery rate of the SEIR parameter set. Kept for interface
    # compatibility; the I -> R transition uses gammaI.
    "gamma": 0.0,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.05,
    "alpha": 0.1,
    "S0": None,       # None -> N minus all other initial compartments
    "E0": 0,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}


class IsolationSEIRModel(InfectiousDiseaseModel):
    """Seven-state SEIR model with isolation and hospitalisation."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive(cfg["N"], "N")
        self.beta = require_nonnegative(cfg["beta"], "beta")
        self.sigma = require_nonnegative(cfg["sigma"], "sigma")
        self.gamma = require_nonnegative(cfg["gamma"], "gamma")
        self.q = require_nonnegative(cfg["q"], "q")
        self.deltaI = require_nonnegative(cfg["deltaI"], "deltaI")
        self.gammaI = require_nonnegative(cfg["gammaI"], "gammaI")
        self.lambda_val = require_nonnegative(cfg["lambda_val"], "lambda_val")
        self.deltaH = require_nonnegative(cfg["deltaH"], "deltaH")
        self.alpha = require_nonnegative(cfg["alpha"], "alpha")

        others = {
            "E0": require_nonnegative(cfg["E0"], "E0"),
            "I0": require_nonnegative(cfg["I0"], "I0"),
            "Sq0": require_nonnegative(cfg["Sq0"], "Sq0"),
            "Eq0": require_nonnegative(cfg["Eq0"], "Eq0"),
            "H0": require_nonnegative(cfg["H0"], "H0"),
            "R0": require_nonnegative(cfg["R0"], "R0"),
        }
        if cfg["S0"] is None:
            s0 = self.N - sum(others.values())
        else:
            s0 = require_nonnegative(cfg["S0"], "S0")
        counts = {"S0": s0, **others}
        validate_initial_conditions(self.N, counts)

        self.initial_state = np.array([
            s0, others["E0"], others["I0"], others["Sq0"],
            others["Eq0"], others["H0"], others["R0"],
        ], dtype=float)
        self.steps_per_day = steps_per_day(cfg["dt"])
        super().__init__("IsolationSEIR", require_positive_int(cfg["days"], "days"))

        # Filled by solve_ode()
        self.time = None
        self.S = self.E = self.I = None
        self.Sq = self.Eq = self.H = self.R = None

    def _rhs(self, _t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, r = y
        infection = self.beta * s * i / self.N
        isolate_s = self.q * s
        release_sq = self.lambda_val * sq
        progression = self.sigma * e
        isolate_e = self.q * e
        release_eq = self.alpha * eq
        hospitalise = self.deltaI * i
        recover_i = self.gammaI * i
        recover_h = self.deltaH * h
        return np.array([
            -infection - isolate_s + release_sq,               # S
            infection - progression - isolate_e,               # E
            progression + release_eq - hospitalise - recover_i,  # I
            isolate_s - release_sq,                            # Sq
            isolate_e - release_eq,                            # Eq
            hospitalise - recover_h,                           # H
            recover_i + recover_h,                             # R
        ])

    def solve_ode(self) -> dict:
        """Integrate the system over ``duration_days``.

        Sets the attributes S, E, I, Sq, Eq, H, R (numpy arrays, one value
        per day) and ``time``. Also returns them in a dictionary.
        """
        states = integrate_daily(self._rhs, self.initial_state,
                                 self.duration_days, self.steps_per_day)
        self.time = np.arange(self.duration_days + 1, dtype=float)
        self.S = states[:, 0].copy()
        self.E = states[:, 1].copy()
        self.I = states[:, 2].copy()
        self.Sq = states[:, 3].copy()
        self.Eq = states[:, 4].copy()
        self.H = states[:, 5].copy()
        self.R = states[:, 6].copy()
        return {
            "time": self.time, "S": self.S, "E": self.E, "I": self.I,
            "Sq": self.Sq, "Eq": self.Eq, "H": self.H, "R": self.R,
        }
