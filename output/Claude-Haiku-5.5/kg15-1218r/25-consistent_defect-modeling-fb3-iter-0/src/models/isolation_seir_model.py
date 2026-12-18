"""Improved SEIR model with isolation (Sq, Eq) and hospital treatment (H).

State vector order: S, E, I, R, Sq, Eq, H.
Transitions (rates per day):
    S  -> E   : beta * S * I / N         (infection)
    S  -> Sq  : q * S                    (isolation of susceptibles)
    Sq -> S   : alpha * Sq               (release from isolation)
    E  -> I   : sigma * E                (onset of infectiousness)
    E  -> Eq  : lambda_val * E           (isolation of exposed)
    Eq -> R   : gamma * Eq               (clearance of isolated exposed)
    I  -> H   : deltaI * I               (hospitalisation)
    I  -> R   : gammaI * I               (recovery)
    H  -> R   : deltaH * H               (discharge)
A rate of 0 disables the corresponding transition.
"""
from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from .base import EpidemicModel, integrate_ode
from .parameter_validator import ParameterValidator

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.02,
    "alpha": 0.01,
    "E0": 0,
    "I0": 1,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}


def no_isolation_config(config: Dict[str, Any]) -> Dict[str, Any]:
    """Return a copy of ``config`` with all isolation measures switched off."""
    cfg = dict(config)
    cfg["q"] = 0.0
    cfg["lambda_val"] = 0.0
    cfg["alpha"] = 0.0
    return cfg


class IsolationSEIRModel(EpidemicModel):
    """Seven-state SEIR model with isolation and hospitalisation."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        user_cfg = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user_cfg)
        if "S0" not in user_cfg:
            try:
                others = sum(float(cfg[k]) for k in ("E0", "I0", "R0", "Sq0", "Eq0", "H0"))
                cfg["S0"] = float(cfg["N"]) - others
            except (TypeError, ValueError):
                cfg["S0"] = None
        result = ParameterValidator().validate_isolation(cfg)
        if not result.is_valid:
            raise ValueError(f"invalid isolation SEIR parameters: {result.error_message}")
        super().__init__("IsolationSEIR", cfg["days"], cfg["dt"])
        self.config = cfg
        self.N = float(cfg["N"])
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.q = float(cfg["q"])
        self.deltaI = float(cfg["deltaI"])
        self.gammaI = float(cfg["gammaI"])
        self.lambda_val = float(cfg["lambda_val"])
        self.deltaH = float(cfg["deltaH"])
        self.alpha = float(cfg["alpha"])
        self.initial_state = np.array([cfg["S0"], cfg["E0"], cfg["I0"], cfg["R0"],
                                       cfg["Sq0"], cfg["Eq0"], cfg["H0"]], dtype=float)
        self.time = np.arange(self.duration_days + 1, dtype=float)
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = np.zeros(0)

    def _derivative(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-state system."""
        s, e, i, r, sq, eq, h = y
        infection = self.beta * s * i / self.N
        iso_s = self.q * s
        release_sq = self.alpha * sq
        progress = self.sigma * e
        iso_e = self.lambda_val * e
        clear_eq = self.gamma * eq
        hospitalise = self.deltaI * i
        recover_i = self.gammaI * i
        discharge = self.deltaH * h
        d_s = -infection - iso_s + release_sq
        d_e = infection - progress - iso_e
        d_i = progress - hospitalise - recover_i
        d_r = recover_i + discharge + clear_eq
        d_sq = iso_s - release_sq
        d_eq = iso_e - clear_eq
        d_h = hospitalise - discharge
        return np.array([d_s, d_e, d_i, d_r, d_sq, d_eq, d_h])

    def solve_ode(self) -> None:
        """Integrate the system and set attributes S, E, I, Sq, Eq, H, R."""
        traj = integrate_ode(self._derivative, self.initial_state,
                             self.duration_days, self.time_step)
        self.time = np.arange(self.duration_days + 1, dtype=float)
        self.S = traj[:, 0]
        self.E = traj[:, 1]
        self.I = traj[:, 2]
        self.R = traj[:, 3]
        self.Sq = traj[:, 4]
        self.Eq = traj[:, 5]
        self.H = traj[:, 6]
