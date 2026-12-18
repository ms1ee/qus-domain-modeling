"""Improved SEIR model with isolation states and hospital treatment.

Seven compartments: S, E, I, R, Sq (isolated susceptible), Eq (isolated
exposed), H (hospitalised). Transitions and rates (per day):

    S  -> E  : beta * r * S * I / N      infection
    E  -> I  : sigma * E                 end of incubation
    I  -> R  : gamma * I                 recovery
    I  -> H  : deltaI * I                hospitalisation
    H  -> R  : gammaI * H                recovery in hospital
    S  -> Sq : q * S                     isolation of susceptibles
    E  -> Eq : q * E                     isolation of exposed individuals
    Sq -> S  : lambda_val * Sq           release from susceptible isolation
    Eq -> E  : alpha * Eq                release from exposed isolation
    Eq -> H  : deltaH * Eq               isolated exposed who fall ill

A rate of zero disables the corresponding transition. The total population
N = S + E + I + R + Sq + Eq + H is conserved by construction.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from models.numerics import rk4_integrate
from validation import (
    check_compartments,
    require_non_negative,
    require_positive,
    require_positive_int,
)

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.03,
    "r": 20.0,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.02,
    "deltaH": 0.05,
    "alpha": 0.02,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation and hospitalisation."""

    STATE_ORDER = ("S", "E", "I", "R", "Sq", "Eq", "H")

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.N = require_positive_int("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.r = require_non_negative("r", cfg["r"])
        self.sigma = require_non_negative("sigma", cfg["sigma"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.q = require_non_negative("q", cfg["q"])
        self.deltaI = require_non_negative("deltaI", cfg["deltaI"])
        self.gammaI = require_non_negative("gammaI", cfg["gammaI"])
        self.lambda_val = require_non_negative("lambda_val", cfg["lambda_val"])
        self.deltaH = require_non_negative("deltaH", cfg["deltaH"])
        self.alpha = require_non_negative("alpha", cfg["alpha"])
        self.E0 = require_non_negative("E0", cfg["E0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.Sq0 = require_non_negative("Sq0", cfg["Sq0"])
        self.Eq0 = require_non_negative("Eq0", cfg["Eq0"])
        self.H0 = require_non_negative("H0", cfg["H0"])
        self.R0 = require_non_negative("R0", cfg["R0"])
        s0 = cfg["S0"] if cfg["S0"] is not None else (
            self.N - self.E0 - self.I0 - self.R0 - self.Sq0 - self.Eq0 - self.H0
        )
        self.S0 = require_non_negative("S0", s0)
        check_compartments(
            self.N,
            {
                "S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0,
                "Sq0": self.Sq0, "Eq0": self.Eq0, "H0": self.H0,
            },
        )
        self.days = require_positive_int("days", cfg["days"])
        self.dt = require_positive("dt", cfg["dt"])
        self.initial_state = np.array(
            [self.S0, self.E0, self.I0, self.R0, self.Sq0, self.Eq0, self.H0],
            dtype=float,
        )
        # Result arrays, populated by solve_ode().
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def _deriv(self, t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-state system."""
        s, e, i, _, sq, eq, h = y
        infection = self.beta * self.r * s * i / self.N
        isolate_s = self.q * s
        release_sq = self.lambda_val * sq
        progression = self.sigma * e
        isolate_e = self.q * e
        release_eq = self.alpha * eq
        hospitalise_eq = self.deltaH * eq
        recover_i = self.gamma * i
        hospitalise_i = self.deltaI * i
        recover_h = self.gammaI * h
        d_s = -infection - isolate_s + release_sq
        d_e = infection - progression - isolate_e + release_eq
        d_i = progression - recover_i - hospitalise_i
        d_r = recover_i + recover_h
        d_sq = isolate_s - release_sq
        d_eq = isolate_e - release_eq - hospitalise_eq
        d_h = hospitalise_i + hospitalise_eq - recover_h
        return np.array([d_s, d_e, d_i, d_r, d_sq, d_eq, d_h])

    def solve_ode(self) -> Dict[str, np.ndarray]:
        """Integrate the system; sets S, E, I, Sq, Eq, H, R attributes (daily arrays)."""
        trajectory = rk4_integrate(self._deriv, self.initial_state, self.days, self.dt)
        self.S = trajectory[:, 0]
        self.E = trajectory[:, 1]
        self.I = trajectory[:, 2]
        self.R = trajectory[:, 3]
        self.Sq = trajectory[:, 4]
        self.Eq = trajectory[:, 5]
        self.H = trajectory[:, 6]
        return self.states_as_dict()

    def states_as_dict(self) -> Dict[str, np.ndarray]:
        """Return the solved compartments as a dictionary keyed by state name."""
        if self.S is None:
            raise RuntimeError("solve_ode() must be called before reading results")
        return {name: getattr(self, name) for name in self.STATE_ORDER}
