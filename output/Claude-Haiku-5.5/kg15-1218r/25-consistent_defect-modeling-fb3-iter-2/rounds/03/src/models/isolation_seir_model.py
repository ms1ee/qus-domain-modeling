"""Seven-state SEIR model with isolation measures (Sq, Eq) and hospital treatment (H).

States: S, E, I, Sq (isolated susceptible), Eq (isolated exposed), H (hospitalised), R.

Transitions (rates per day, mass action where applicable):
  S  -> E   : beta * S * I / N         (infection)
  S  -> Sq  : q * S                    (isolation of susceptibles)
  Sq -> S   : alpha * Sq               (release from isolation)
  E  -> I   : sigma * E                (onset of infectiousness)
  E  -> Eq  : lambda_val * E           (isolation of exposed individuals)
  Eq -> R   : gamma * Eq               (recovery of isolated exposed individuals)
  I  -> H   : deltaI * I               (hospitalisation)
  I  -> R   : gammaI * I               (recovery of infectious individuals)
  H  -> R   : deltaH * H               (recovery in hospital)

A rate of 0 disables the corresponding transition.
"""

from __future__ import annotations

import time
from typing import Dict

import numpy as np
from scipy.integrate import solve_ivp

from models.validation import ParameterValidator

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")
TRANSITION_NAMES = (
    "S->E", "S->Sq", "Sq->S", "E->I", "E->Eq", "Eq->R", "I->H", "I->R", "H->R",
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.1,
    "gamma": 0.05,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.02,
    "deltaH": 0.03,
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
    """Isolation SEIR model solved with an adaptive ODE integrator (LSODA)."""

    model_name = "IsolationSEIR"
    state_count = 7
    transition_count = 9

    def __init__(self, config=None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        validator = ParameterValidator()
        validator.validate_isolation(cfg)
        validator.raise_if_invalid("Isolation SEIR model: ")
        self.config = cfg
        self.N = int(cfg["N"])
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.q = float(cfg["q"])
        self.deltaI = float(cfg["deltaI"])
        self.gammaI = float(cfg["gammaI"])
        self.lambda_val = float(cfg["lambda_val"])
        self.deltaH = float(cfg["deltaH"])
        self.alpha = float(cfg["alpha"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.initial_state = np.array(
            [cfg["S0"], cfg["E0"], cfg["I0"], cfg["Sq0"], cfg["Eq0"], cfg["H0"], cfg["R0"]],
            dtype=float,
        )
        self.time = None
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None
        self.runtime_seconds = 0.0

    def transition_flows(self, y: np.ndarray) -> Dict[str, float]:
        """Return the instantaneous flow (people per day) of each transition."""
        s, e, i, sq, eq, h, _ = y
        return {
            "S->E": self.beta * s * i / self.N,
            "S->Sq": self.q * s,
            "Sq->S": self.alpha * sq,
            "E->I": self.sigma * e,
            "E->Eq": self.lambda_val * e,
            "Eq->R": self.gamma * eq,
            "I->H": self.deltaI * i,
            "I->R": self.gammaI * i,
            "H->R": self.deltaH * h,
        }

    def _derivatives(self, _t: float, y: np.ndarray) -> np.ndarray:
        f = self.transition_flows(y)
        d_s = -f["S->E"] - f["S->Sq"] + f["Sq->S"]
        d_e = f["S->E"] - f["E->I"] - f["E->Eq"]
        d_i = f["E->I"] - f["I->H"] - f["I->R"]
        d_sq = f["S->Sq"] - f["Sq->S"]
        d_eq = f["E->Eq"] - f["Eq->R"]
        d_h = f["I->H"] - f["H->R"]
        d_r = f["I->R"] + f["H->R"] + f["Eq->R"]
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self) -> dict:
        """Solve the ODE system; sets attributes S, E, I, Sq, Eq, H, R and time.

        Returns the same arrays as a dictionary for convenience.
        """
        start = time.perf_counter()
        t_eval = np.arange(self.days + 1, dtype=float)
        sol = solve_ivp(
            self._derivatives,
            (0.0, float(self.days)),
            self.initial_state,
            t_eval=t_eval,
            method="LSODA",
            rtol=1e-8,
            atol=1e-10,
        )
        if not sol.success:
            raise RuntimeError(f"isolation SEIR ODE solver failed: {sol.message}")
        y = np.maximum(sol.y, 0.0)
        self.time = sol.t.copy()
        self.S, self.E, self.I, self.Sq, self.Eq, self.H, self.R = (row.copy() for row in y)
        self.runtime_seconds = time.perf_counter() - start
        return self.as_dict()

    def as_dict(self) -> dict:
        """Return the solved trajectories as a dictionary of arrays."""
        if self.time is None:
            raise RuntimeError("call solve_ode() before requesting results")
        return {
            "time": self.time,
            "S": self.S,
            "E": self.E,
            "I": self.I,
            "Sq": self.Sq,
            "Eq": self.Eq,
            "H": self.H,
            "R": self.R,
        }
