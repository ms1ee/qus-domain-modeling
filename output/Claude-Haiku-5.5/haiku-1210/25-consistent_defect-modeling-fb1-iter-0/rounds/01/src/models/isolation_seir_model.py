"""Improved SEIR model with isolation mechanisms (seven compartments).

Compartments: S, E, I, Sq (susceptible isolation), Eq (exposed isolation),
H (hospital treatment), R.

Transitions (rates per day):
    S  -> E    beta * S * I / N            infection
    S  -> Sq   q * S                       susceptible isolation
    Sq -> S    alpha * Sq                  release from isolation
    E  -> I    sigma * E                   incubation ends
    E  -> Eq   lambda_val * E              exposed isolation
    Eq -> H    deltaH * Eq                 isolated exposed hospitalised
    I  -> H    deltaI * I                  hospitalisation
    I  -> R    gamma * I                   recovery
    H  -> R    gammaI * H                  recovery in hospital
A rate of 0 disables the corresponding transition.
"""
from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from models.ode_solver import integrate_daily
from validation import fill_susceptible, raise_if_invalid, validate_model_config

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.6,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.02,
    "alpha": 0.0,
    "S0": None,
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
    """Seven-state SEIR model with susceptible/exposed isolation and hospital care."""

    RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
                 "lambda_val", "deltaH", "alpha")
    COMPARTMENT_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        fill_susceptible(cfg, ("E0", "I0", "Sq0", "Eq0", "H0", "R0"))
        raise_if_invalid(validate_model_config(
            cfg, rate_keys=self.RATE_KEYS, compartment_keys=self.COMPARTMENT_KEYS))
        self.config = cfg
        self.N = int(cfg["N"])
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
        self._initial = np.array([float(cfg["S0"]), float(cfg["E0"]), float(cfg["I0"]),
                                  float(cfg["Sq0"]), float(cfg["Eq0"]), float(cfg["H0"]),
                                  float(cfg["R0"])])
        self.time: np.ndarray = np.arange(self.days + 1)
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = np.zeros(0)

    def _rhs(self, _t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-state system (total population conserved)."""
        s, e, i, sq, eq, h, _r = y
        infection = self.beta * s * i / self.N
        s_to_sq = self.q * s
        sq_to_s = self.alpha * sq
        e_to_i = self.sigma * e
        e_to_eq = self.lambda_val * e
        eq_to_h = self.deltaH * eq
        i_to_h = self.deltaI * i
        i_to_r = self.gamma * i
        h_to_r = self.gammaI * h
        return np.array([
            -infection - s_to_sq + sq_to_s,          # S
            infection - e_to_i - e_to_eq,            # E
            e_to_i - i_to_h - i_to_r,                # I
            s_to_sq - sq_to_s,                       # Sq
            e_to_eq - eq_to_h,                       # Eq
            i_to_h + eq_to_h - h_to_r,               # H
            i_to_r + h_to_r,                         # R
        ])

    def solve_ode(self) -> None:
        """Integrate the system and store daily arrays as attributes S, E, I, Sq, Eq, H, R."""
        traj = integrate_daily(self._rhs, self._initial, self.days, self.dt)
        self.time = np.arange(self.days + 1)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()

    def peak_infected(self) -> float:
        """Return the maximum of the infectious compartment after solve_ode()."""
        return float(np.max(self.I)) if self.I.size else float("nan")
