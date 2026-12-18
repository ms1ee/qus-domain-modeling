"""Improved SEIR model with isolation mechanisms (seven state variables).

State vector: [S, E, I, Sq, Eq, H, R]
    S   susceptible            Sq  susceptible in isolation
    E   exposed (incubating)   Eq  exposed in isolation
    I   infectious             H   hospitalised
    R   recovered

Transitions (rates per day):
    S  -> E   beta * S * I / N         (infection)
    S  -> Sq  q * S                    (susceptible isolation)
    Sq -> S   lambda_val * Sq          (release from isolation)
    E  -> I   sigma * E                (symptom onset)
    E  -> Eq  q * E                    (exposed isolation)
    Eq -> E   deltaH * Eq              (release of isolated exposed)
    Eq -> I   alpha * Eq               (isolated exposed become infectious)
    I  -> H   deltaI * I               (hospitalisation)
    I  -> R   gamma * I                (recovery without hospital)
    H  -> R   gammaI * H               (recovery in hospital)

A rate of 0 disables the corresponding transition.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

import numpy as np

from .ode_utils import check_float, integrate_daily, validate_time_settings

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 1000000,
    "beta": 0.2,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.1,
    "deltaH": 0.05,
    "alpha": 0.1,
    "S0": None,
    "E0": 0,
    "I0": 100,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}


class IsolationSEIRModel:
    """SEIR model extended with susceptible and exposed isolation and hospitalisation.

    After ``solve_ode()`` the attributes S, E, I, Sq, Eq, H, R and time hold
    numpy arrays with one value per day.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = check_float("N", cfg["N"], minimum=0.0, strict_min=True)
        self.beta = check_float("beta", cfg["beta"], minimum=0.0)
        self.sigma = check_float("sigma", cfg["sigma"], minimum=0.0)
        self.gamma = check_float("gamma", cfg["gamma"], minimum=0.0)
        self.q = check_float("q", cfg["q"], minimum=0.0)
        self.deltaI = check_float("deltaI", cfg["deltaI"], minimum=0.0)
        self.gammaI = check_float("gammaI", cfg["gammaI"], minimum=0.0)
        self.lambda_val = check_float("lambda_val", cfg["lambda_val"], minimum=0.0)
        self.deltaH = check_float("deltaH", cfg["deltaH"], minimum=0.0)
        self.alpha = check_float("alpha", cfg["alpha"], minimum=0.0)

        self.E0 = check_float("E0", cfg["E0"], minimum=0.0)
        self.I0 = check_float("I0", cfg["I0"], minimum=0.0)
        self.Sq0 = check_float("Sq0", cfg["Sq0"], minimum=0.0)
        self.Eq0 = check_float("Eq0", cfg["Eq0"], minimum=0.0)
        self.H0 = check_float("H0", cfg["H0"], minimum=0.0)
        self.R0 = check_float("R0", cfg["R0"], minimum=0.0)
        others = self.E0 + self.I0 + self.Sq0 + self.Eq0 + self.H0 + self.R0
        if cfg["S0"] is None:
            self.S0 = self.N - others
        else:
            self.S0 = check_float("S0", cfg["S0"], minimum=0.0)
        if self.S0 < 0.0 or self.S0 + others > self.N * (1.0 + 1e-9):
            raise ValueError("initial compartments exceed the total population N")

        self.days, self.dt = validate_time_settings(cfg["days"], cfg["dt"])
        self.initial_state = np.array(
            [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0], dtype=float
        )
        self.time: Optional[np.ndarray] = None
        self.S: Optional[np.ndarray] = None
        self.E: Optional[np.ndarray] = None
        self.I: Optional[np.ndarray] = None
        self.Sq: Optional[np.ndarray] = None
        self.Eq: Optional[np.ndarray] = None
        self.H: Optional[np.ndarray] = None
        self.R: Optional[np.ndarray] = None

    def _derivatives(self, _t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, r = y
        infection = self.beta * s * i / self.N
        iso_s = self.q * s
        release_sq = self.lambda_val * sq
        progression = self.sigma * e
        iso_e = self.q * e
        release_eq = self.deltaH * eq
        onset_eq = self.alpha * eq
        hospitalisation = self.deltaI * i
        recovery_i = self.gamma * i
        recovery_h = self.gammaI * h

        ds = -infection + release_sq - iso_s
        de = infection - progression - iso_e + release_eq
        di = progression + onset_eq - hospitalisation - recovery_i
        dsq = iso_s - release_sq
        deq = iso_e - release_eq - onset_eq
        dh = hospitalisation - recovery_h
        dr = recovery_i + recovery_h
        return np.array([ds, de, di, dsq, deq, dh, dr])

    def solve_ode(self) -> None:
        """Integrate the model and store the results in the instance attributes."""
        states = integrate_daily(self._derivatives, self.initial_state, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = states[:, 0].copy()
        self.E = states[:, 1].copy()
        self.I = states[:, 2].copy()
        self.Sq = states[:, 3].copy()
        self.Eq = states[:, 4].copy()
        self.H = states[:, 5].copy()
        self.R = states[:, 6].copy()
        logger.info("Isolation SEIR solved: %d days, q=%g", self.days, self.q)
