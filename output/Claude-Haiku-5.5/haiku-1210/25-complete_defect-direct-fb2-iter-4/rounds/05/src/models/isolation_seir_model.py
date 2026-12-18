"""Seven-state SEIR model with isolation and hospitalisation.

States: S (susceptible), E (exposed), I (infectious), Sq (susceptible in
isolation), Eq (exposed in isolation), H (hospitalised), R (removed).

Transitions (rates per day):
    S  -> E   beta * S * I / N         (infection)
    E  -> I   sigma * E                (end of incubation)
    I  -> H   deltaI * I               (hospitalisation)
    I  -> R   gamma * I                (recovery without hospitalisation)
    H  -> R   gammaI * H               (recovery in hospital)
    S  -> Sq  q * S                    (isolation of susceptibles)
    Sq -> S   lambda_val * Sq          (release from isolation)
    E  -> Eq  alpha * E                (isolation of exposed)
    Eq -> R   deltaH * Eq              (clearance of isolated exposed)

Isolated individuals (Sq, Eq) do not generate new infections.
A rate of 0 disables the corresponding transition.
"""

from __future__ import annotations

import logging

import numpy as np

from models.base import integrate_euler, merge_config
from validation import (
    require_non_negative,
    require_population_sum,
    require_positive,
    require_positive_int,
)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.25,
    "sigma": 0.2,
    "gamma": 0.02,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.02,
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
    "dt": 0.1,
}

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation measures."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.sigma = require_positive("sigma", cfg["sigma"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.q = require_non_negative("q", cfg["q"])
        self.deltaI = require_non_negative("deltaI", cfg["deltaI"])
        self.gammaI = require_non_negative("gammaI", cfg["gammaI"])
        self.lambda_val = require_non_negative("lambda_val", cfg["lambda_val"])
        self.deltaH = require_non_negative("deltaH", cfg["deltaH"])
        self.alpha = require_non_negative("alpha", cfg["alpha"])
        self.S0 = require_non_negative("S0", cfg["S0"])
        self.E0 = require_non_negative("E0", cfg["E0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.Sq0 = require_non_negative("Sq0", cfg["Sq0"])
        self.Eq0 = require_non_negative("Eq0", cfg["Eq0"])
        self.H0 = require_non_negative("H0", cfg["H0"])
        self.R0 = require_non_negative("R0", cfg["R0"])
        require_population_sum(
            self.N,
            {
                "S0": self.S0,
                "E0": self.E0,
                "I0": self.I0,
                "Sq0": self.Sq0,
                "Eq0": self.Eq0,
                "H0": self.H0,
                "R0": self.R0,
            },
        )
        self.days = require_positive_int("days", cfg["days"])
        self.dt = require_positive("dt", cfg["dt"])
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None
        self.time = None

    def _derivative(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-state system."""
        S, E, I, Sq, Eq, H, R = y
        new_infections = self.beta * S * I / self.N
        dS = -new_infections - self.q * S + self.lambda_val * Sq
        dE = new_infections - (self.sigma + self.alpha) * E
        dI = self.sigma * E - (self.deltaI + self.gamma) * I
        dSq = self.q * S - self.lambda_val * Sq
        dEq = self.alpha * E - self.deltaH * Eq
        dH = self.deltaI * I - self.gammaI * H
        dR = self.gamma * I + self.gammaI * H + self.deltaH * Eq
        return np.array([dS, dE, dI, dSq, dEq, dH, dR])

    def solve_ode(self) -> None:
        """Integrate the model and store daily arrays in the attributes S, E, I, Sq, Eq, H, R."""
        y0 = np.array(
            [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0],
            dtype=float,
        )
        traj = integrate_euler(self._derivative, y0, self.days, self.dt)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
        self.time = np.arange(self.days + 1, dtype=float)

    def to_dict(self) -> dict:
        """Return the solved trajectories as a dictionary of arrays."""
        if self.S is None:
            raise RuntimeError("solve_ode() must be called before to_dict()")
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
