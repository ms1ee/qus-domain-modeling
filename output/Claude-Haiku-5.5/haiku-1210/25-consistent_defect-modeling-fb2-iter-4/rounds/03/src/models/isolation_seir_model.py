"""Improved SEIR model with isolation measures and seven compartments.

Compartments: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised) and R (removed). Transitions (rates per day):

    S  -> E   beta * S * I / N         infection
    S  -> Sq  q * S                    susceptible isolation
    Sq -> S   alpha * Sq               release from isolation
    E  -> I   sigma * E                onset of infectiousness
    E  -> Eq  lambda_val * E           exposed isolation
    Eq -> I   sigma * Eq               isolated exposed progress
    Eq -> R   gamma * Eq               isolated exposed recover
    I  -> H   deltaI * I               hospitalisation
    I  -> R   gammaI * I               recovery
    H  -> R   deltaH * H               discharge from hospital

A rate of 0 disables the corresponding transition.
"""
from __future__ import annotations

import numpy as np

from models.common import default_susceptible, merge_config, rk4_integrate
from models.validation import ParameterValidator

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.5,
    "sigma": 0.2,
    "gamma": 0.05,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.02,
    "alpha": 0.05,
    "S0": None,
    "E0": 5,
    "I0": 5,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")
INITIAL_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


class IsolationSEIRModel:
    """Seven-compartment SEIR model with susceptible/exposed isolation and hospital care."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        if cfg["S0"] is None:
            cfg["S0"] = default_susceptible(cfg, [k for k in INITIAL_KEYS if k != "S0"])
        ParameterValidator().ensure_valid(
            cfg,
            rates=("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
                   "lambda_val", "deltaH", "alpha"),
            initial=INITIAL_KEYS,
        )
        self.config = cfg
        self.N = cfg["N"]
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
        self.y0 = [float(cfg[k]) for k in INITIAL_KEYS]
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def _derivatives(self, _t, y):
        s, e, i, sq, eq, h, _r = y
        n = float(self.N)
        infection = self.beta * s * i / n
        to_sq = self.q * s
        from_sq = self.alpha * sq
        to_eq = self.lambda_val * e
        dS = -infection - to_sq + from_sq
        dE = infection - self.sigma * e - to_eq
        dI = self.sigma * e + self.sigma * eq - (self.deltaI + self.gammaI) * i
        dSq = to_sq - from_sq
        dEq = to_eq - self.sigma * eq - self.gamma * eq
        dH = self.deltaI * i - self.deltaH * h
        dR = self.gammaI * i + self.deltaH * h + self.gamma * eq
        return np.array([dS, dE, dI, dSq, dEq, dH, dR])

    def solve_ode(self):
        """Integrate the model; sets attributes S, E, I, Sq, Eq, H, R (one value per day)."""
        out = rk4_integrate(self._derivatives, self.y0, self.days, self.dt)
        self.time = np.arange(self.days + 1)
        self.S, self.E, self.I, self.Sq, self.Eq, self.H, self.R = (
            out[:, idx].copy() for idx in range(len(STATE_NAMES))
        )
        return self

    def results(self) -> dict:
        """Return the solved trajectories as a dictionary (call solve_ode first)."""
        if self.time is None:
            self.solve_ode()
        result = {"time": self.time}
        for name in STATE_NAMES:
            result[name] = getattr(self, name)
        return result
