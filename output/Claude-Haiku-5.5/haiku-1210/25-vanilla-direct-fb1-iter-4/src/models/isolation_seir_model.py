"""Seven-compartment SEIR model with isolation and hospitalisation.

Compartments: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised), R (removed).

Transitions (per day):
    S  -> E  : beta * S * I / N            (infection by infectious I only)
    S  -> Sq : q * S                       (susceptible isolation)
    Sq -> S  : lambda_val * Sq             (release from isolation)
    E  -> I  : sigma * E                   (progression to infectious)
    E  -> Eq : q * E                       (exposed isolation)
    Eq -> I  : alpha * Eq                  (isolated exposed progression)
    Eq -> R  : gamma * Eq                  (recovery of isolated exposed)
    I  -> H  : deltaI * I                  (hospitalisation)
    I  -> R  : gammaI * I                  (recovery of infectious)
    H  -> R  : deltaH * H                  (discharge of hospital patients)

A rate of zero disables the corresponding transition.
"""

from __future__ import annotations

import numpy as np

from .ode_utils import (integrate_daily, validate_compartments,
                        validate_number, validate_time_params)

RATE_NAMES = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
              "lambda_val", "deltaH", "alpha")

DEFAULT_CONFIG = {
    "N": 58500000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.01,
    "deltaH": 0.02,
    "alpha": 0.05,
    "S0": None,
    "E0": 10,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}


class IsolationSEIRModel:
    """SEIR model extended with isolation (Sq, Eq) and hospital (H) states."""

    def __init__(self, config=None):
        cfg = {**DEFAULT_CONFIG, **(config or {})}
        self.N = validate_number("N", cfg["N"], 0, strict=True)
        for name in RATE_NAMES:
            setattr(self, name, validate_number(name, cfg[name], 0))
        E0 = validate_number("E0", cfg["E0"], 0)
        I0 = validate_number("I0", cfg["I0"], 0)
        Sq0 = validate_number("Sq0", cfg["Sq0"], 0)
        Eq0 = validate_number("Eq0", cfg["Eq0"], 0)
        H0 = validate_number("H0", cfg["H0"], 0)
        R0 = validate_number("R0", cfg["R0"], 0)
        if cfg["S0"] is None:
            S0 = self.N - E0 - I0 - Sq0 - Eq0 - H0 - R0
        else:
            S0 = validate_number("S0", cfg["S0"], 0)
        validate_compartments(self.N, {"S0": S0, "E0": E0, "I0": I0, "Sq0": Sq0,
                                       "Eq0": Eq0, "H0": H0, "R0": R0})
        self.initial_state = np.array([S0, E0, I0, Sq0, Eq0, H0, R0], dtype=float)
        self.days, self.dt = validate_time_params(cfg["days"], cfg["dt"])
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def derivative(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side for y = [S, E, I, Sq, Eq, H, R]."""
        S, E, I, Sq, Eq, H, R = y
        infection = self.beta * S * I / self.N
        iso_s = self.q * S
        release = self.lambda_val * Sq
        progress_e = self.sigma * E
        iso_e = self.q * E
        progress_eq = self.alpha * Eq
        recover_eq = self.gamma * Eq
        hospitalise = self.deltaI * I
        recover_i = self.gammaI * I
        discharge = self.deltaH * H
        dS = -infection - iso_s + release
        dE = infection - progress_e - iso_e
        dSq = iso_s - release
        dEq = iso_e - progress_eq - recover_eq
        dI = progress_e + progress_eq - hospitalise - recover_i
        dH = hospitalise - discharge
        dR = recover_i + discharge + recover_eq
        return np.array([dS, dE, dI, dSq, dEq, dH, dR])

    def solve_ode(self) -> None:
        """Integrate the model and store one value per day in the attributes
        S, E, I, Sq, Eq, H, R (numpy arrays) and time."""
        traj = integrate_daily(self.derivative, self.initial_state, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = traj[:, 0]
        self.E = traj[:, 1]
        self.I = traj[:, 2]
        self.Sq = traj[:, 3]
        self.Eq = traj[:, 4]
        self.H = traj[:, 5]
        self.R = traj[:, 6]
