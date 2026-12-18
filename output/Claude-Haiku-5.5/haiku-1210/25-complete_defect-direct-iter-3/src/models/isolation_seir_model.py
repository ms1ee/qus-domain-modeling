"""Improved SEIR model with isolation mechanisms (seven-state model).

States: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
        H (hospital treatment), R.

Transitions (rates per day):
    S  -> E   beta * S * I / N
    S  -> Sq  q * S
    Sq -> S   lambda_val * Sq
    E  -> I   sigma * E
    E  -> Eq  q * E
    Eq -> I   alpha * Eq
    I  -> H   deltaI * I
    I  -> R   gammaI * I
    H  -> R   deltaH * H
A rate of zero disables the corresponding transition.
The parameter ``gamma`` is the baseline recovery rate used for the basic reproduction
number R0 = beta / gamma (PRD definition).
"""

from __future__ import annotations

import logging
from typing import Any

import numpy as np

from numerics import rk4_integrate
from validation import (
    ensure_compartments_within_population,
    ensure_nonnegative,
    ensure_positive,
    ensure_positive_int,
    merge_config,
)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: dict[str, Any] = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.01,
    "deltaH": 0.02,
    "alpha": 0.1,
    "S0": None,  # None -> N minus all other initial compartments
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
    """Seven-state SEIR model with exposed/susceptible isolation and hospitalisation."""

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        self.N = ensure_positive("N", cfg["N"])
        self.beta = ensure_nonnegative("beta", cfg["beta"])
        self.sigma = ensure_nonnegative("sigma", cfg["sigma"])
        self.gamma = ensure_positive("gamma", cfg["gamma"])
        self.q = ensure_nonnegative("q", cfg["q"])
        self.deltaI = ensure_nonnegative("deltaI", cfg["deltaI"])
        self.gammaI = ensure_nonnegative("gammaI", cfg["gammaI"])
        self.lambda_val = ensure_nonnegative("lambda_val", cfg["lambda_val"])
        self.deltaH = ensure_nonnegative("deltaH", cfg["deltaH"])
        self.alpha = ensure_nonnegative("alpha", cfg["alpha"])
        self.E0 = ensure_nonnegative("E0", cfg["E0"])
        self.I0 = ensure_nonnegative("I0", cfg["I0"])
        self.Sq0 = ensure_nonnegative("Sq0", cfg["Sq0"])
        self.Eq0 = ensure_nonnegative("Eq0", cfg["Eq0"])
        self.H0 = ensure_nonnegative("H0", cfg["H0"])
        self.R0_init = ensure_nonnegative("R0", cfg["R0"])
        if cfg.get("S0") is None:
            self.S0 = self.N - (self.E0 + self.I0 + self.Sq0 + self.Eq0 + self.H0 + self.R0_init)
        else:
            self.S0 = ensure_nonnegative("S0", cfg["S0"])
        ensure_compartments_within_population(
            self.N,
            {
                "S0": self.S0,
                "E0": self.E0,
                "I0": self.I0,
                "Sq0": self.Sq0,
                "Eq0": self.Eq0,
                "H0": self.H0,
                "R0": self.R0_init,
            },
        )
        self.days = ensure_positive_int("days", cfg["days"])
        self.dt = ensure_positive("dt", cfg["dt"])
        self.R0_basic = self.beta / self.gamma
        self.time: np.ndarray | None = None
        self.S: np.ndarray | None = None
        self.E: np.ndarray | None = None
        self.I: np.ndarray | None = None
        self.Sq: np.ndarray | None = None
        self.Eq: np.ndarray | None = None
        self.H: np.ndarray | None = None
        self.R: np.ndarray | None = None

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, r = y
        force = self.beta * s * i / self.N
        d_s = -force - self.q * s + self.lambda_val * sq
        d_e = force - self.sigma * e - self.q * e
        d_i = self.sigma * e + self.alpha * eq - (self.deltaI + self.gammaI) * i
        d_sq = self.q * s - self.lambda_val * sq
        d_eq = self.q * e - self.alpha * eq
        d_h = self.deltaI * i - self.deltaH * h
        d_r = self.gammaI * i + self.deltaH * h
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self) -> None:
        """Integrate the system and set the attributes S, E, I, Sq, Eq, H, R, time."""
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0_init]
        trajectory = rk4_integrate(self._rhs, y0, self.days, self.dt)
        self.S = trajectory[:, 0].copy()
        self.E = trajectory[:, 1].copy()
        self.I = trajectory[:, 2].copy()
        self.Sq = trajectory[:, 3].copy()
        self.Eq = trajectory[:, 4].copy()
        self.H = trajectory[:, 5].copy()
        self.R = trajectory[:, 6].copy()
        self.time = np.arange(self.days + 1, dtype=float)
        totals = trajectory.sum(axis=1)
        deviation = float(np.max(np.abs(totals - self.N)))
        if deviation > 1e-6 * self.N:
            logger.warning("mass conservation deviation of %.3g in isolation model", deviation)

    def as_dict(self) -> dict[str, np.ndarray]:
        """Return the solved trajectories as a dictionary."""
        if self.time is None:
            raise RuntimeError("solve_ode() must be called before as_dict()")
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
