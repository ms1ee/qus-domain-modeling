"""Seven-state SEIR model with isolation and hospital treatment.

States: S, E, I, R, Sq (susceptible in isolation), Eq (exposed in isolation), H (hospital).
Transitions (rates per day):
    S  -> E   beta*S*I/N          (infection)
    S  -> Sq  q*S                 (isolation of susceptibles)
    Sq -> S   alpha*Sq            (release from isolation)
    E  -> I   sigma*E             (onset of infectiousness)
    E  -> Eq  lambda_val*E        (exposed isolation)
    Eq -> H   deltaH*Eq           (hospital treatment of isolated exposed)
    I  -> H   deltaI*I            (hospitalisation)
    I  -> R   gamma*I             (recovery without hospitalisation)
    H  -> R   gammaI*H            (recovery in hospital)
A rate of 0 disables the corresponding transition.
"""

from __future__ import annotations

import logging
from typing import Optional

import numpy as np

from models.common import (check_compartments, check_count, check_dt,
                           check_non_negative, check_positive, rk4_integrate)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 58_500_000, "beta": 0.6, "sigma": 0.2, "gamma": 0.1, "q": 0.000001,
    "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05, "deltaH": 0.1,
    "alpha": 0.001, "E0": 200, "I0": 100, "Sq0": 0, "Eq0": 0, "H0": 0,
    "R0": 0, "days": 70, "dt": 0.1,
}


class IsolationSEIRModel:
    """SEIR model extended with isolation (Sq, Eq) and hospital (H) compartments."""

    STATES = ("S", "E", "I", "R", "Sq", "Eq", "H")

    def __init__(self, config: Optional[dict] = None) -> None:
        user = dict(config or {})
        cfg = {**DEFAULT_CONFIG, **user}
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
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
        others = self.E0 + self.I0 + self.Sq0 + self.Eq0 + self.H0 + self.R0
        S0 = user["S0"] if "S0" in user else self.N - others
        self.S0 = check_non_negative("S0", S0)
        check_compartments(self.N, {"S0": self.S0, "E0": self.E0, "I0": self.I0,
                                    "Sq0": self.Sq0, "Eq0": self.Eq0,
                                    "H0": self.H0, "R0": self.R0})
        self.days = check_count("days", cfg["days"])
        self.dt = check_dt(cfg["dt"])
        self.time = None
        self.S = self.E = self.I = self.R = None
        self.Sq = self.Eq = self.H = None

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-state system (order S,E,I,R,Sq,Eq,H)."""
        S, E, I, R, Sq, Eq, H = y
        infection = self.beta * S * I / self.N
        to_sq = self.q * S
        release = self.alpha * Sq
        to_eq = self.lambda_val * E
        onset = self.sigma * E
        eq_to_h = self.deltaH * Eq
        i_to_h = self.deltaI * I
        i_recover = self.gamma * I
        h_recover = self.gammaI * H
        dS = -infection - to_sq + release
        dE = infection - onset - to_eq
        dI = onset - i_to_h - i_recover
        dR = i_recover + h_recover
        dSq = to_sq - release
        dEq = to_eq - eq_to_h
        dH = i_to_h + eq_to_h - h_recover
        return np.array([dS, dE, dI, dR, dSq, dEq, dH])

    def solve_ode(self) -> None:
        """Integrate the model and store per-day arrays in S, E, I, Sq, Eq, H, R."""
        y0 = np.array([self.S0, self.E0, self.I0, self.R0, self.Sq0, self.Eq0, self.H0])
        out = rk4_integrate(self._rhs, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        (self.S, self.E, self.I, self.R,
         self.Sq, self.Eq, self.H) = (out[:, k].copy() for k in range(len(self.STATES)))
        logger.info("Isolation SEIR solved: peak I=%.1f", float(self.I.max()))
