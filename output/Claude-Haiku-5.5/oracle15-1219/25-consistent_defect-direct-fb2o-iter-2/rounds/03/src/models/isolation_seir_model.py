"""Improved SEIR model with isolation mechanisms (seven compartments).

Compartments: S (susceptible), E (exposed), I (infectious), Sq (susceptible
in isolation), Eq (exposed in isolation), H (hospitalised), R (recovered).

Transitions and rates (all per day):
    S  -> E   : beta * S * I / N            (infection)
    S  -> Sq  : q * S                       (susceptible isolation)
    Sq -> S   : lambda_val * Sq             (release from isolation)
    E  -> I   : sigma * E                   (onset of infectiousness)
    E  -> Eq  : alpha * E                   (exposed isolation)
    Eq -> R   : gamma * Eq                  (clearance of isolated exposed)
    I  -> H   : deltaI * I                  (hospitalisation)
    I  -> R   : gammaI * I                  (natural recovery)
    H  -> R   : deltaH * H                  (discharge from hospital)

A rate of zero disables the corresponding transition.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from models.common import (integrate_daily, merge_config, require_nonnegative,
                           require_positive, validate_population,
                           validate_time_settings)

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000, "beta": 0.3, "sigma": 0.2, "gamma": 0.05, "q": 1e-6,
    "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.01, "deltaH": 0.05,
    "alpha": 0.1, "S0": None, "E0": 0, "I0": 1, "Sq0": 0, "Eq0": 0,
    "H0": 0, "R0": 0, "days": 70, "dt": 0.1,
}

RATE_NAMES = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
              "lambda_val", "deltaH", "alpha")
STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")


class IsolationSEIRModel:
    """Seven-compartment SEIR model with susceptible/exposed isolation and
    hospital treatment."""

    def __init__(self, config: Optional[Dict[str, Any]]) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive("N", cfg["N"])
        for name in RATE_NAMES:
            setattr(self, name, require_nonnegative(name, cfg[name]))

        init_values = {}
        for name in ("E0", "I0", "Sq0", "Eq0", "H0", "R0"):
            init_values[name] = require_nonnegative(name, cfg[name])
        s0 = cfg["S0"]
        if s0 is None:
            s0 = self.N - sum(init_values.values())
        self.S0 = require_nonnegative("S0", s0)
        self.days, self.dt, _ = validate_time_settings(cfg["days"], cfg["dt"])

        self.y0 = np.array([self.S0, init_values["E0"], init_values["I0"],
                            init_values["Sq0"], init_values["Eq0"],
                            init_values["H0"], init_values["R0"]], dtype=float)
        validate_population(self.N, dict(zip(STATE_NAMES, self.y0)))

        # Output attributes, filled by solve_ode().
        self.time = None
        self.S = self.E = self.I = None
        self.Sq = self.Eq = self.H = self.R = None

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, _ = y
        f_infection = self.beta * s * i / self.N
        f_susc_iso = self.q * s
        f_release = self.lambda_val * sq
        f_onset = self.sigma * e
        f_exp_iso = self.alpha * e
        f_eq_clear = self.gamma * eq
        f_hosp = self.deltaI * i
        f_recover = self.gammaI * i
        f_discharge = self.deltaH * h
        return np.array([
            -f_infection - f_susc_iso + f_release,            # S
            f_infection - f_onset - f_exp_iso,                # E
            f_onset - f_hosp - f_recover,                     # I
            f_susc_iso - f_release,                           # Sq
            f_exp_iso - f_eq_clear,                           # Eq
            f_hosp - f_discharge,                             # H
            f_eq_clear + f_recover + f_discharge,             # R
        ])

    def solve_ode(self) -> None:
        """Integrate the system and set the attributes S, E, I, Sq, Eq, H, R."""
        y = integrate_daily(self._rhs, self.y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = y[:, 0].copy()
        self.E = y[:, 1].copy()
        self.I = y[:, 2].copy()
        self.Sq = y[:, 3].copy()
        self.Eq = y[:, 4].copy()
        self.H = y[:, 5].copy()
        self.R = y[:, 6].copy()
