"""Improved SEIR model with isolation mechanisms (seven compartments).

Compartments: S, E, I, Sq (isolated susceptible), Eq (isolated exposed), H (hospitalised), R.

Transitions (all per-day rates):
    S  -> E   beta * S * I / N            (infection)
    S  -> Sq  q * S * I                   (isolation of susceptibles reached by contact)
    E  -> I   sigma * E                   (onset of infectiousness)
    E  -> Eq  lambda_val * E              (exposed isolation)
    I  -> H   deltaI * I                  (hospitalisation)
    I  -> R   gammaI * I                  (recovery without hospital treatment)
    H  -> R   deltaH * H                  (discharge after hospital treatment)
    Sq -> S   alpha * Sq                  (release from isolation)
    Eq -> E   alpha * Eq                  (release from isolation)

A rate equal to 0 disables the corresponding transition.
"""
from __future__ import annotations

import numpy as np
from scipy.integrate import solve_ivp

from validation import (
    check_population_sum,
    merge_config,
    require_days,
    require_dt,
    require_nonnegative,
    require_positive,
)

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.01,
    "deltaH": 0.02,
    "alpha": 0.05,
    "S0": None,       # None -> N minus the other initial compartments
    "E0": 0,
    "I0": 1,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

# Tolerances of the adaptive ODE solver used by solve_ode().
SOLVER_RTOL = 1e-10
SOLVER_ATOL = 1e-10


class IsolationSEIRModel:
    """SEIR model extended with susceptible isolation, exposed isolation and hospitalisation."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.sigma = require_nonnegative("sigma", cfg["sigma"])
        self.gamma = require_nonnegative("gamma", cfg["gamma"])
        self.q = require_nonnegative("q", cfg["q"])
        self.deltaI = require_nonnegative("deltaI", cfg["deltaI"])
        self.gammaI = require_nonnegative("gammaI", cfg["gammaI"])
        self.lambda_val = require_nonnegative("lambda_val", cfg["lambda_val"])
        self.deltaH = require_nonnegative("deltaH", cfg["deltaH"])
        self.alpha = require_nonnegative("alpha", cfg["alpha"])
        self.E0 = require_nonnegative("E0", cfg["E0"])
        self.I0 = require_nonnegative("I0", cfg["I0"])
        self.Sq0 = require_nonnegative("Sq0", cfg["Sq0"])
        self.Eq0 = require_nonnegative("Eq0", cfg["Eq0"])
        self.H0 = require_nonnegative("H0", cfg["H0"])
        self.R0_init = require_nonnegative("R0", cfg["R0"])
        others = self.E0 + self.I0 + self.Sq0 + self.Eq0 + self.H0 + self.R0_init
        if cfg.get("S0") is None:
            self.S0 = self.N - others
        else:
            self.S0 = require_nonnegative("S0", cfg["S0"])
        self.days = require_days(cfg["days"])
        self.dt = require_dt(cfg["dt"])
        check_population_sum(
            {
                "S0": self.S0, "E0": self.E0, "I0": self.I0, "Sq0": self.Sq0,
                "Eq0": self.Eq0, "H0": self.H0, "R0": self.R0_init,
            },
            self.N,
            "isolation SEIR model",
        )
        self.config = cfg
        # Result attributes filled by solve_ode().
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None
        self.results = None

    def derivatives(self, y):
        """Right-hand side of the seven-compartment system."""
        S, E, I, Sq, Eq, H, R = y
        infection = self.beta * S * I / self.N
        quarantine_s = self.q * S * I
        onset = self.sigma * E
        exposed_iso = self.lambda_val * E
        hospitalise = self.deltaI * I
        recover_i = self.gammaI * I
        discharge = self.deltaH * H
        release_sq = self.alpha * Sq
        release_eq = self.alpha * Eq
        dS = -infection - quarantine_s + release_sq
        dE = infection - onset - exposed_iso + release_eq
        dI = onset - hospitalise - recover_i
        dSq = quarantine_s - release_sq
        dEq = exposed_iso - release_eq
        dH = hospitalise - discharge
        dR = recover_i + discharge
        return np.array([dS, dE, dI, dSq, dEq, dH, dR], dtype=float)

    def solve_ode(self):
        """Integrate the system accurately and set attributes S, E, I, Sq, Eq, H, R.

        An adaptive stiff-capable solver (LSODA) with tight tolerances is used, and
        values are reported at every integer day from 0 to ``days``. The same arrays
        are also returned as a dict (keys: time, S, E, I, Sq, Eq, H, R).
        """
        y0 = np.array(
            [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0_init], dtype=float
        )
        t_eval = np.arange(self.days + 1, dtype=float)
        sol = solve_ivp(
            lambda _t, y: self.derivatives(y),
            (0.0, float(self.days)),
            y0,
            method="LSODA",
            t_eval=t_eval,
            rtol=SOLVER_RTOL,
            atol=SOLVER_ATOL,
        )
        if not sol.success or sol.y.shape[1] != self.days + 1:
            raise ValueError(f"ODE solver failed: {sol.message}")
        if not np.all(np.isfinite(sol.y)):
            raise ValueError("numerical integration diverged (non-finite state values)")
        traj = np.maximum(sol.y.T, 0.0)  # remove round-off-level negatives
        self.time = t_eval
        for index, name in enumerate(STATE_NAMES):
            setattr(self, name, traj[:, index].copy())
        self.results = {"time": self.time, **{name: getattr(self, name) for name in STATE_NAMES}}
        return self.results
