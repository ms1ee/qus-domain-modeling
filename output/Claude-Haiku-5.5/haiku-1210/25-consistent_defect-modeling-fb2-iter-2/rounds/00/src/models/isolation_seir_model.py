"""Improved SEIR model with isolation mechanisms (PRD 2.3).

State vector: S, E, I, R, Sq (susceptible isolation), Eq (exposed isolation),
H (hospital treatment).

Transitions (rates per day):
    S  -> E   beta * S * I / N           (infection)
    S  -> Sq  q * S                      (susceptible isolation)
    Sq -> S   alpha * Sq                 (release from isolation)
    E  -> I   sigma * E                  (incubation ends)
    E  -> Eq  lambda_val * E             (exposed isolation)
    Eq -> H   deltaH * Eq                (isolated exposed moved to hospital)
    I  -> R   gamma * I                  (recovery)
    I  -> H   deltaI * I                 (hospitalization)
    H  -> R   gammaI * H                 (recovery in hospital)

A rate of 0 disables the corresponding transition.
"""
from __future__ import annotations

import copy

import numpy as np

from config import ISOLATION_SEIR_DEFAULTS
from models.integrator import integrate_daily
from validation import ParameterValidator, ValidationError

REQUIRED_KEYS = ("N", "beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val",
                 "deltaH", "alpha", "S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0", "days", "dt")


def no_isolation_config(config: dict) -> dict:
    """Return a copy of ``config`` with every isolation-related transition disabled."""
    cfg = copy.deepcopy(config)
    cfg["q"] = 0.0
    cfg["lambda_val"] = 0.0
    cfg["deltaH"] = 0.0
    cfg["alpha"] = 0.0
    return cfg


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation and hospitalization."""

    def __init__(self, config):
        if config is not None and not isinstance(config, dict):
            raise ValidationError("CONFIG_TYPE", "config must be a dict")
        cfg = {**ISOLATION_SEIR_DEFAULTS, **(config or {})}
        v = ParameterValidator("IsolationSEIR")
        v.check_missing(cfg, REQUIRED_KEYS)
        self.config = cfg
        self.N = v.check_population(cfg["N"])
        self.beta = v.check_non_negative("beta", cfg["beta"])
        self.sigma = v.check_non_negative("sigma", cfg["sigma"])
        self.gamma = v.check_non_negative("gamma", cfg["gamma"])
        self.q = v.check_non_negative("q", cfg["q"])
        self.deltaI = v.check_non_negative("deltaI", cfg["deltaI"])
        self.gammaI = v.check_non_negative("gammaI", cfg["gammaI"])
        self.lambda_val = v.check_non_negative("lambda_val", cfg["lambda_val"])
        self.deltaH = v.check_non_negative("deltaH", cfg["deltaH"])
        self.alpha = v.check_non_negative("alpha", cfg["alpha"])
        self.S0 = v.check_non_negative("S0", cfg["S0"])
        self.E0 = v.check_non_negative("E0", cfg["E0"])
        self.I0 = v.check_non_negative("I0", cfg["I0"])
        self.Sq0 = v.check_non_negative("Sq0", cfg["Sq0"])
        self.Eq0 = v.check_non_negative("Eq0", cfg["Eq0"])
        self.H0 = v.check_non_negative("H0", cfg["H0"])
        self.R0 = v.check_non_negative("R0", cfg["R0"])
        self.days = v.check_days(cfg["days"])
        self.dt = v.check_dt(cfg["dt"])
        v.check_initial_conditions(self.N, {
            "S0": self.S0, "E0": self.E0, "I0": self.I0, "Sq0": self.Sq0,
            "Eq0": self.Eq0, "H0": self.H0, "R0": self.R0})
        # Results, filled by solve_ode().
        self.time = None
        self.S = self.E = self.I = self.R = None
        self.Sq = self.Eq = self.H = None

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-state system."""
        S, E, I, R, Sq, Eq, H = y
        infection = self.beta * S * I / self.N
        exposed_isolation = self.lambda_val * E
        dS = -infection - self.q * S + self.alpha * Sq
        dE = infection - self.sigma * E - exposed_isolation
        dI = self.sigma * E - self.gamma * I - self.deltaI * I
        dR = self.gamma * I + self.gammaI * H
        dSq = self.q * S - self.alpha * Sq
        dEq = exposed_isolation - self.deltaH * Eq
        dH = self.deltaI * I + self.deltaH * Eq - self.gammaI * H
        return np.array([dS, dE, dI, dR, dSq, dEq, dH])

    def solve_ode(self) -> dict:
        """Integrate the system and set the attributes S, E, I, Sq, Eq, H, R.

        Each attribute is a numpy array with one value per day (day 0..days).
        Also sets ``time``. Returns the same arrays in a dict for convenience.
        """
        y0 = np.array([self.S0, self.E0, self.I0, self.R0, self.Sq0, self.Eq0, self.H0],
                      dtype=float)
        traj = integrate_daily(self._rhs, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = traj[:, 0]
        self.E = traj[:, 1]
        self.I = traj[:, 2]
        self.R = traj[:, 3]
        self.Sq = traj[:, 4]
        self.Eq = traj[:, 5]
        self.H = traj[:, 6]
        return {"time": self.time, "S": self.S, "E": self.E, "I": self.I, "R": self.R,
                "Sq": self.Sq, "Eq": self.Eq, "H": self.H}
