"""Improved SEIR model with isolation and hospital treatment.

Seven compartments (order used internally):
    S   susceptible
    E   exposed (incubating, not isolated)
    I   infectious (not isolated)
    Sq  susceptible in isolation
    Eq  exposed in isolation
    H   hospitalised
    R   recovered

Transitions (rates per day):
    S  -> E   beta * S * I / N                 (infection)
    S  -> Sq  q * S                            (isolation of susceptibles)
    Sq -> S   lambda_val * Sq                  (release from isolation)
    E  -> I   sigma * E                        (onset of infectiousness)
    E  -> Eq  alpha * E                        (isolation of exposed)
    Eq -> H   deltaH * Eq                      (exposed-isolated cases admitted)
    I  -> H   deltaI * I                       (hospitalisation)
    I  -> R   gamma * I                        (recovery)
    H  -> R   gammaI * H                       (recovery in hospital)
A rate of 0 disables the corresponding transition.
"""

from __future__ import annotations

import numpy as np

from models.numerics import (check_population_sum, merge_config, require_days,
                             require_dt, require_nonnegative, require_positive,
                             rk4_integrate)

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")
INITIAL_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.02,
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
    """SEIR model extended with isolation (Sq, Eq) and hospitalisation (H)."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = int(require_positive("N", cfg["N"]))
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.sigma = require_positive("sigma", cfg["sigma"])
        self.gamma = require_nonnegative("gamma", cfg["gamma"])
        self.q = require_nonnegative("q", cfg["q"])
        self.deltaI = require_nonnegative("deltaI", cfg["deltaI"])
        self.gammaI = require_nonnegative("gammaI", cfg["gammaI"])
        self.lambda_val = require_nonnegative("lambda_val", cfg["lambda_val"])
        self.deltaH = require_nonnegative("deltaH", cfg["deltaH"])
        self.alpha = require_nonnegative("alpha", cfg["alpha"])
        self.initial_conditions = {}
        for name, key in zip(STATE_NAMES, INITIAL_KEYS):
            self.initial_conditions[name] = require_nonnegative(key, cfg[key])
        check_population_sum(self.N, self.initial_conditions)
        self.days = require_days(cfg["days"])
        self.dt = require_dt(cfg["dt"])
        # Results, filled by solve_ode().
        self.time = None
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None
        self.solution = None

    def _derivative(self, y):
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, r = y
        new_infections = self.beta * s * i / self.N
        isolate_s = self.q * s
        release_sq = self.lambda_val * sq
        isolate_e = self.alpha * e
        return np.array([
            -new_infections - isolate_s + release_sq,          # dS
            new_infections - self.sigma * e - isolate_e,       # dE
            self.sigma * e - (self.deltaI + self.gamma) * i,   # dI
            isolate_s - release_sq,                            # dSq
            isolate_e - self.deltaH * eq,                      # dEq
            self.deltaI * i + self.deltaH * eq - self.gammaI * h,  # dH
            self.gamma * i + self.gammaI * h,                  # dR
        ])

    def solve_ode(self):
        """Integrate the system and store one value per day in the attributes."""
        y0 = [self.initial_conditions[name] for name in STATE_NAMES]
        traj = rk4_integrate(self._derivative, y0, self.days, self.dt)
        self.solution = traj
        self.time = np.arange(self.days + 1)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
