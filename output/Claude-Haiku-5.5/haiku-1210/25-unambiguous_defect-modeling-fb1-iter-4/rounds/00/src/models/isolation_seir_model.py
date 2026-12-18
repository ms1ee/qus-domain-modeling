"""Seven-state SEIR model with isolation and hospital treatment.

States: S, E, I, Sq (isolated susceptible), Eq (isolated exposed), H (hospitalised), R.

Transitions (rates are per day):
    S  -> E   beta * S * I / N           (infection)
    S  -> Sq  q * S                      (isolation of susceptibles)
    Sq -> S   lambda_val * Sq            (release from isolation)
    E  -> I   sigma * E                  (onset of infectiousness)
    E  -> Eq  alpha * E                  (isolation of exposed individuals)
    Eq -> H   deltaH * Eq                (hospitalisation of isolated exposed)
    I  -> H   deltaI * I                 (hospitalisation of infectious)
    I  -> R   gamma * I                  (natural recovery)
    H  -> R   gammaI * H                 (recovery in hospital)

A rate of zero disables the corresponding transition.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from models.common import (check_days, check_dt, check_non_negative,
                           check_positive, rk4_integrate)

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 58500000,
    "beta": 0.35,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.1,
    "deltaH": 0.1,
    "alpha": 0.05,
    "S0": None,
    "E0": 50,
    "I0": 50,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}


class IsolationSEIRModel:
    """SEIR model extended with isolation (Sq, Eq) and hospital (H) compartments."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = int(check_positive("N", cfg["N"]))
        self.beta = check_non_negative("beta", cfg["beta"])
        self.sigma = check_non_negative("sigma", cfg["sigma"])
        self.gamma = check_non_negative("gamma", cfg["gamma"])
        self.q = check_non_negative("q", cfg["q"])
        self.deltaI = check_non_negative("deltaI", cfg["deltaI"])
        self.gammaI = check_non_negative("gammaI", cfg["gammaI"])
        self.lambda_val = check_non_negative("lambda_val", cfg["lambda_val"])
        self.deltaH = check_non_negative("deltaH", cfg["deltaH"])
        self.alpha = check_non_negative("alpha", cfg["alpha"])
        self.E0 = check_non_negative("E0", cfg["E0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.Sq0 = check_non_negative("Sq0", cfg["Sq0"])
        self.Eq0 = check_non_negative("Eq0", cfg["Eq0"])
        self.H0 = check_non_negative("H0", cfg["H0"])
        self.R0 = check_non_negative("R0", cfg["R0"])
        if cfg.get("S0") is None:
            self.S0 = float(self.N - self.E0 - self.I0 - self.Sq0
                            - self.Eq0 - self.H0 - self.R0)
        else:
            self.S0 = check_non_negative("S0", cfg["S0"])
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        self._validate()

        # Results populated by solve_ode()
        self.time: Optional[np.ndarray] = None
        self.S: Optional[np.ndarray] = None
        self.E: Optional[np.ndarray] = None
        self.I: Optional[np.ndarray] = None
        self.Sq: Optional[np.ndarray] = None
        self.Eq: Optional[np.ndarray] = None
        self.H: Optional[np.ndarray] = None
        self.R: Optional[np.ndarray] = None

    def _validate(self) -> None:
        """Ensure the initial compartments fit inside the population."""
        total = (self.S0 + self.E0 + self.I0 + self.Sq0
                 + self.Eq0 + self.H0 + self.R0)
        if total > self.N * (1 + 1e-9):
            raise ValueError(f"initial compartments sum to {total}, exceeding N={self.N}")

    def _deriv(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, r = y
        infection = self.beta * s * i / self.N
        isolate_s = self.q * s
        release_sq = self.lambda_val * sq
        onset = self.sigma * e
        isolate_e = self.alpha * e
        hospital_eq = self.deltaH * eq
        hospital_i = self.deltaI * i
        recover_i = self.gamma * i
        recover_h = self.gammaI * h
        return np.array([
            -infection - isolate_s + release_sq,          # S
            infection - onset - isolate_e,                # E
            onset - hospital_i - recover_i,               # I
            isolate_s - release_sq,                       # Sq
            isolate_e - hospital_eq,                      # Eq
            hospital_i + hospital_eq - recover_h,         # H
            recover_i + recover_h,                        # R
        ])

    def solve_ode(self) -> None:
        """Integrate the model and store one value per day in the attributes
        S, E, I, Sq, Eq, H, R (and the day index in `time`)."""
        self._validate()
        history = rk4_integrate(
            self._deriv,
            [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0],
            self.days,
            self.dt,
        )
        self.time = np.arange(self.days + 1)
        self.S = history[:, 0]
        self.E = history[:, 1]
        self.I = history[:, 2]
        self.Sq = history[:, 3]
        self.Eq = history[:, 4]
        self.H = history[:, 5]
        self.R = history[:, 6]

    def peak_infected(self) -> float:
        """Return the maximum of the infectious compartment after solve_ode()."""
        if self.I is None:
            raise RuntimeError("call solve_ode() before requesting results")
        return float(np.max(self.I))
