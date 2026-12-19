"""Improved SEIR model with isolation states (Sq, Eq) and hospital treatment (H)."""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

import numpy as np

from .base_model import (
    check_population_split,
    merge_config,
    rk4_integrate,
    validate_non_negative,
    validate_positive_int,
    validate_time_step,
)

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.1,
    "gamma": 0.05,        # natural recovery of infectious people (I -> R)
    "q": 1e-6,            # isolation rate per contact (S -> Sq, E -> Eq)
    "deltaI": 0.13,       # hospitalization rate (I -> H)
    "gammaI": 0.007,      # recovery rate in hospital (H -> R)
    "lambda_val": 0.0,    # optional release from susceptible isolation (Sq -> S)
    "deltaH": 0.0,        # optional progression of isolated exposed (Eq -> I)
    "alpha": 0.0,         # optional release from exposed isolation (Eq -> E)
    "S0": None,           # None -> remainder of N
    "E0": 0.0,
    "I0": 10.0,
    "Sq0": 0.0,
    "Eq0": 0.0,
    "H0": 0.0,
    "R0": 0.0,
    "days": 70,
    "dt": 1.0,
}

MANDATORY_TRANSITIONS = 7  # S->E, S->Sq, E->I, E->Eq, I->H, I->R, H->R


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation of susceptible and exposed people.

    States: S, E, I, Sq (isolated susceptible), Eq (isolated exposed), H (hospitalized), R.

    Transitions:
        S -> E   beta * S * I / N         (infection)
        S -> Sq  q * S * I                (isolation of susceptibles)
        E -> I   sigma * E                (onset of infectiousness)
        E -> Eq  q * E * I                (isolation of exposed)
        I -> H   deltaI * I               (hospitalization)
        I -> R   gamma * I                (natural recovery)
        H -> R   gammaI * H               (recovery in hospital)
    Optional transitions (enabled when their rate is > 0):
        Sq -> S  lambda_val * Sq
        Eq -> E  alpha * Eq
        Eq -> I  deltaH * Eq
    """

    def __init__(self, config: Optional[Mapping[str, Any]]):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = validate_positive_int(cfg["N"], "N")
        self.days = validate_positive_int(cfg["days"], "days")
        self.dt = validate_time_step(cfg["dt"])

        self.beta = validate_non_negative(cfg["beta"], "beta")
        self.sigma = validate_non_negative(cfg["sigma"], "sigma")
        self.gamma = validate_non_negative(cfg["gamma"], "gamma")
        self.q = validate_non_negative(cfg["q"], "q")
        self.deltaI = validate_non_negative(cfg["deltaI"], "deltaI")
        self.gammaI = validate_non_negative(cfg["gammaI"], "gammaI")
        self.lambda_val = validate_non_negative(cfg["lambda_val"], "lambda_val")
        self.deltaH = validate_non_negative(cfg["deltaH"], "deltaH")
        self.alpha = validate_non_negative(cfg["alpha"], "alpha")

        self.E0 = validate_non_negative(cfg["E0"], "E0")
        self.I0 = validate_non_negative(cfg["I0"], "I0")
        self.Sq0 = validate_non_negative(cfg["Sq0"], "Sq0")
        self.Eq0 = validate_non_negative(cfg["Eq0"], "Eq0")
        self.H0 = validate_non_negative(cfg["H0"], "H0")
        self.R0 = validate_non_negative(cfg["R0"], "R0")
        if cfg["S0"] is None:
            self.S0 = self.N - (self.E0 + self.I0 + self.Sq0 + self.Eq0 + self.H0 + self.R0)
        else:
            self.S0 = validate_non_negative(cfg["S0"], "S0")
        check_population_split(
            self.N,
            {
                "S0": self.S0, "E0": self.E0, "I0": self.I0, "Sq0": self.Sq0,
                "Eq0": self.Eq0, "H0": self.H0, "R0": self.R0,
            },
        )

        optional_rates = (self.lambda_val, self.deltaH, self.alpha)
        self.state_transition_count = MANDATORY_TRANSITIONS + sum(
            1 for rate in optional_rates if rate > 0
        )
        self._y0 = np.array([self.S0, self.E0, self.I0, self.Sq0,
                             self.Eq0, self.H0, self.R0], dtype=float)

        # Populated by solve_ode()
        self.time: Optional[np.ndarray] = None
        self.S: Optional[np.ndarray] = None
        self.E: Optional[np.ndarray] = None
        self.I: Optional[np.ndarray] = None
        self.Sq: Optional[np.ndarray] = None
        self.Eq: Optional[np.ndarray] = None
        self.H: Optional[np.ndarray] = None
        self.R: Optional[np.ndarray] = None

    def _derivative(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, r = y
        n = self.N
        f_se = self.beta * s * i / n          # S -> E
        f_ssq = self.q * s * i                # S -> Sq
        f_sqs = self.lambda_val * sq          # Sq -> S (optional)
        f_ei = self.sigma * e                 # E -> I
        f_eeq = self.q * e * i                # E -> Eq
        f_eqe = self.alpha * eq               # Eq -> E (optional)
        f_eqi = self.deltaH * eq              # Eq -> I (optional)
        f_ih = self.deltaI * i                # I -> H
        f_ir = self.gamma * i                 # I -> R
        f_hr = self.gammaI * h                # H -> R

        d_s = -f_se - f_ssq + f_sqs
        d_e = f_se - f_ei - f_eeq + f_eqe
        d_i = f_ei + f_eqi - f_ih - f_ir
        d_sq = f_ssq - f_sqs
        d_eq = f_eeq - f_eqe - f_eqi
        d_h = f_ih - f_hr
        d_r = f_ir + f_hr
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self) -> None:
        """Integrate the system and store one value per day in the S, E, I, Sq, Eq, H, R attrs."""
        out = rk4_integrate(self._derivative, self._y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = out[:, 0].copy()
        self.E = out[:, 1].copy()
        self.I = out[:, 2].copy()
        self.Sq = out[:, 3].copy()
        self.Eq = out[:, 4].copy()
        self.H = out[:, 5].copy()
        self.R = out[:, 6].copy()

    def total_isolated(self) -> np.ndarray:
        """Return Sq + Eq + H per day (requires solve_ode first)."""
        if self.Sq is None:
            raise RuntimeError("call solve_ode() before reading results")
        return self.Sq + self.Eq + self.H
