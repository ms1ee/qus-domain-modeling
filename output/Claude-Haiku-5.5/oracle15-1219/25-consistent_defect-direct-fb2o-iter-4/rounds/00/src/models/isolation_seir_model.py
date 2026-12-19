"""Improved SEIR model with isolation measures (seven compartments).

Compartments (state vector order)::

    S   susceptible
    E   exposed (incubating, not isolated)
    I   infectious (not isolated)
    Sq  susceptible in isolation (quarantined)
    Eq  exposed in isolation
    H   hospitalised
    R   removed (recovered or cleared)

Transitions (flow rates in parentheses)::

    S  -> E   beta * S * I / N         (infection)
    E  -> I   sigma * E                (end of incubation)
    I  -> R   gamma * I                (recovery)
    S  -> Sq  q * S                    (isolation of susceptibles)
    Sq -> S   alpha * Sq               (release from isolation)
    E  -> Eq  lambda_val * E           (isolation of exposed individuals)
    Eq -> R   deltaH * Eq              (clearance of isolated exposed)
    I  -> H   deltaI * I               (hospitalisation)
    H  -> R   gammaI * H               (recovery of hospitalised)

A rate of 0 disables the corresponding transition.  Isolated compartments
(Sq, Eq) do not transmit infection.
"""

from __future__ import annotations

import numpy as np

from models.integrator import rk4_integrate
from models.validation import (check_initial_conditions, check_population,
                               check_rate, check_result_consistency, check_time,
                               to_float)
from settings import get_logger

logger = get_logger("models.isolation_seir")

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.02,
    "alpha": 0.05,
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
    """Seven-compartment SEIR model with isolation and hospitalisation."""

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = {**DEFAULT_CONFIG, **user}
        self.config = cfg
        self.N = check_population(cfg["N"])
        self.beta = check_rate("beta", cfg["beta"])
        self.sigma = check_rate("sigma", cfg["sigma"])
        self.gamma = check_rate("gamma", cfg["gamma"])
        self.q = check_rate("q", cfg["q"])
        self.deltaI = check_rate("deltaI", cfg["deltaI"])
        self.gammaI = check_rate("gammaI", cfg["gammaI"])
        self.lambda_val = check_rate("lambda_val", cfg["lambda_val"])
        self.deltaH = check_rate("deltaH", cfg["deltaH"])
        self.alpha = check_rate("alpha", cfg["alpha"])

        others = {
            "E0": to_float("E0", cfg["E0"]),
            "I0": to_float("I0", cfg["I0"]),
            "Sq0": to_float("Sq0", cfg["Sq0"]),
            "Eq0": to_float("Eq0", cfg["Eq0"]),
            "H0": to_float("H0", cfg["H0"]),
            "R0": to_float("R0", cfg["R0"]),
        }
        if "S0" in user:
            s0 = to_float("S0", user["S0"])
        else:
            s0 = self.N - sum(others.values())
        init = check_initial_conditions(self.N, {"S0": s0, **others})
        self.initial_state = np.array([
            init["S0"], init["E0"], init["I0"], init["Sq0"],
            init["Eq0"], init["H0"], init["R0"],
        ], dtype=float)
        self.days, self.dt = check_time(cfg["days"], cfg["dt"])
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def _derivatives(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, _ = y
        n = self.N
        f_se = self.beta * s * i / n          # S -> E
        f_ei = self.sigma * e                 # E -> I
        f_ir = self.gamma * i                 # I -> R
        f_ssq = self.q * s                    # S -> Sq
        f_sqs = self.alpha * sq               # Sq -> S
        f_eeq = self.lambda_val * e           # E -> Eq
        f_eqr = self.deltaH * eq              # Eq -> R
        f_ih = self.deltaI * i                # I -> H
        f_hr = self.gammaI * h                # H -> R
        return np.array([
            -f_se - f_ssq + f_sqs,
            f_se - f_ei - f_eeq,
            f_ei - f_ir - f_ih,
            f_ssq - f_sqs,
            f_eeq - f_eqr,
            f_ih - f_hr,
            f_ir + f_hr + f_eqr,
        ])

    def solve_ode(self) -> None:
        """Integrate the system and set the attributes S, E, I, Sq, Eq, H, R.

        Each attribute is a numpy array with one value per day (day 0 to days).
        """
        traj = rk4_integrate(self._derivatives, self.initial_state, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        (self.S, self.E, self.I, self.Sq,
         self.Eq, self.H, self.R) = (traj[:, k].copy() for k in range(len(STATE_NAMES)))
        arrays = {name: traj[:, k] for k, name in enumerate(STATE_NAMES)}
        for issue in check_result_consistency(arrays, list(STATE_NAMES), self.N):
            logger.warning("isolation model: %s", issue)
