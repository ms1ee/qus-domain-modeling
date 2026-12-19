"""Seven-state SEIR model with isolation and hospitalisation.

States: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
        H (hospitalised), R (removed).

Transitions (rates are per day):
    S  -> E   beta * S * I / N
    S  -> Sq  q * S * I           (isolation of susceptibles)
    E  -> I   sigma * E
    E  -> Eq  q * E * I           (isolation of exposed)
    I  -> R   gammaI * I          (natural recovery)
    I  -> H   deltaI * I          (hospitalisation)
    H  -> R   deltaH * H          (hospital discharge)
    Sq -> S   lambda_val * Sq     (release from isolation)
    Eq -> E   alpha * Eq          (release from isolation)
    Eq -> R   gamma * Eq          (recovery of isolated exposed)
A rate of zero disables the corresponding transition.
"""
from __future__ import annotations

import logging
from typing import Dict, Optional

import numpy as np

from models.base import (
    InfectiousDiseaseModel,
    merge_config,
    require_days,
    require_dt,
    require_non_negative,
    require_positive,
    rk4_integrate,
)
from settings import DEFAULT_CONFIG

logger = logging.getLogger(__name__)

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")
RATE_NAMES = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
              "lambda_val", "deltaH", "alpha")


class IsolationSEIRModel(InfectiousDiseaseModel):
    """Seven-state SEIR model with isolation; solved with RK4."""

    def __init__(self, config: Optional[dict] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG["isolation"], config)
        population = require_positive("N", cfg["N"])
        for name in RATE_NAMES:
            setattr(self, name, require_non_negative(name, cfg[name]))
        if self.sigma <= 0:
            raise ValueError("sigma must be positive")
        initial = {}
        for name in ("E0", "I0", "Sq0", "Eq0", "H0", "R0"):
            initial[name] = require_non_negative(name, cfg[name])
        others = sum(initial.values())
        s0_value = cfg["S0"] if cfg["S0"] is not None else population - others
        self.S0 = require_non_negative("S0", s0_value)
        self.E0 = initial["E0"]
        self.I0 = initial["I0"]
        self.Sq0 = initial["Sq0"]
        self.Eq0 = initial["Eq0"]
        self.H0 = initial["H0"]
        self.R0 = initial["R0"]
        if abs(self.S0 + others - population) > 1e-6 * population:
            raise ValueError("initial state must sum to N")
        self.days = require_days(cfg["days"])
        self.dt = require_dt(cfg["dt"])
        self.N = population
        # Solution attributes, filled by solve_ode().
        self.time: Optional[np.ndarray] = None
        self.S: Optional[np.ndarray] = None
        self.E: Optional[np.ndarray] = None
        self.I: Optional[np.ndarray] = None
        self.Sq: Optional[np.ndarray] = None
        self.Eq: Optional[np.ndarray] = None
        self.H: Optional[np.ndarray] = None
        self.R: Optional[np.ndarray] = None
        super().__init__("IsolationSEIR", population, self.days)

    def initial_state(self) -> np.ndarray:
        """Initial state vector ordered as STATE_NAMES."""
        return np.array([self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0])

    def _rhs(self, _t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, r = y
        infection = self.beta * s * i / self.N
        iso_s = self.q * s * i
        iso_e = self.q * e * i
        progression = self.sigma * e
        recovery_i = self.gammaI * i
        hospitalise = self.deltaI * i
        discharge = self.deltaH * h
        release_sq = self.lambda_val * sq
        release_eq = self.alpha * eq
        recover_eq = self.gamma * eq
        d_s = -infection - iso_s + release_sq
        d_e = infection - progression - iso_e + release_eq
        d_i = progression - recovery_i - hospitalise
        d_sq = iso_s - release_sq
        d_eq = iso_e - release_eq - recover_eq
        d_h = hospitalise - discharge
        d_r = recovery_i + discharge + recover_eq
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self) -> None:
        """Integrate the system and set the attributes S, E, I, Sq, Eq, H, R."""
        y = rk4_integrate(self._rhs, self.initial_state(), self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S, self.E, self.I, self.Sq, self.Eq, self.H, self.R = (
            y[:, k].copy() for k in range(len(STATE_NAMES))
        )
        logger.info("Isolation SEIR solved: peak I = %.1f", float(np.max(self.I)))

    def results(self) -> Dict[str, np.ndarray]:
        """Return the solved compartments as a dictionary (after solve_ode)."""
        if self.S is None:
            raise RuntimeError("call solve_ode() before results()")
        return {
            "time": self.time, "S": self.S, "E": self.E, "I": self.I,
            "Sq": self.Sq, "Eq": self.Eq, "H": self.H, "R": self.R,
        }
