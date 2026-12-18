"""SEIR model with isolation mechanisms (seven-state model).

States: S (susceptible), E (exposed), I (infectious), Sq (susceptible in
isolation), Eq (exposed in isolation), H (hospitalised), R (recovered).

Transitions (rates per day; a rate of 0 disables a transition):
    S  -> E   beta * S * I / N         infection
    E  -> I   sigma * E                incubation ends
    I  -> R   gamma * I                recovery
    S  -> Sq  q * S * I                isolation of susceptibles triggered by infectious contact
    E  -> Eq  q * E * I                isolation of exposed triggered by infectious contact
    I  -> H   deltaI * I               hospitalisation
    H  -> R   gammaI * H               recovery of hospitalised patients
    Sq -> S   lambda_val * Sq          release from susceptible isolation
    Eq -> E   alpha * Eq               release from exposed isolation
    Eq -> I   deltaH * Eq              isolated exposed individuals becoming infectious
"""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

import numpy as np

from models.base import (merge_config, require_dt, require_int, require_non_negative,
                         require_positive, rk4_integrate)

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.6,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.02,
    "alpha": 0.1,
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
    """SEIR model with susceptible isolation, exposed isolation and hospital treatment."""

    def __init__(self, config):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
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
        if cfg.get("S0") is None:
            self.S0 = self.N - (self.E0 + self.I0 + self.Sq0 + self.Eq0 + self.H0 + self.R0)
        else:
            self.S0 = require_non_negative("S0", cfg["S0"])
        total = self.S0 + self.E0 + self.I0 + self.Sq0 + self.Eq0 + self.H0 + self.R0
        if total > self.N + 1e-9:
            raise ValueError("initial compartments must not exceed N")
        self.days = require_int("days", cfg["days"], minimum=1)
        self.dt = require_dt(cfg["dt"])
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = self.E = self.I = None
        self.Sq = self.Eq = self.H = self.R = None

    def _initial_state(self) -> np.ndarray:
        """Initial state vector ordered as STATE_NAMES."""
        return np.array([self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0],
                        dtype=float)

    def _rhs(self, t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-state system (total population is conserved)."""
        S, E, I, Sq, Eq, H, R = y
        N = self.N
        f_se = self.beta * S * I / N
        f_ei = self.sigma * E
        f_ir = self.gamma * I
        f_ssq = self.q * S * I
        f_eeq = self.q * E * I
        f_ih = self.deltaI * I
        f_hr = self.gammaI * H
        f_sqs = self.lambda_val * Sq
        f_eqe = self.alpha * Eq
        f_eqi = self.deltaH * Eq
        dS = -f_se - f_ssq + f_sqs
        dE = f_se - f_ei - f_eeq + f_eqe
        dI = f_ei + f_eqi - f_ir - f_ih
        dSq = f_ssq - f_sqs
        dEq = f_eeq - f_eqe - f_eqi
        dH = f_ih - f_hr
        dR = f_ir + f_hr
        return np.array([dS, dE, dI, dSq, dEq, dH, dR])

    def solve_ode(self) -> None:
        """Integrate the model and store one value per day in the attributes
        S, E, I, Sq, Eq, H, R (numpy arrays) and time."""
        traj = rk4_integrate(self._rhs, self._initial_state(), self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = traj[:, 0]
        self.E = traj[:, 1]
        self.I = traj[:, 2]
        self.Sq = traj[:, 3]
        self.Eq = traj[:, 4]
        self.H = traj[:, 5]
        self.R = traj[:, 6]

    def to_dict(self) -> Dict[str, np.ndarray]:
        """Return the stored trajectories as a dict (call solve_ode first)."""
        if self.S is None:
            raise RuntimeError("call solve_ode() before to_dict()")
        return {"time": self.time, "S": self.S, "E": self.E, "I": self.I,
                "Sq": self.Sq, "Eq": self.Eq, "H": self.H, "R": self.R}
