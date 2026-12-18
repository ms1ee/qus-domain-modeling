"""Improved SEIR model with isolation measures (seven-compartment model).

Compartments: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised), R (removed).

Transitions and rates (per-day unless stated):
    S  -> E   : beta * S * I / N           (infection)
    S  -> Sq  : q * S * I                  (isolation of susceptible contacts)
    Sq -> S   : lambda_val * Sq            (release from isolation)
    E  -> I   : sigma * E                  (onset of infectiousness)
    E  -> Eq  : q * E * I                  (isolation of exposed individuals)
    Eq -> I   : alpha * Eq                 (isolated exposed become infectious)
    Eq -> R   : gamma * Eq                 (isolated exposed recover directly)
    I  -> H   : deltaI * I                 (hospitalisation)
    I  -> R   : gammaI * I                 (recovery of infectious individuals)
    H  -> R   : deltaH * H                 (discharge from hospital)

A rate of 0 disables the corresponding transition. Sq and Eq do not transmit.
"""

import numpy as np

from models.integrator import rk4_integrate
from models.validation import (
    check_initial_conditions,
    check_non_negative,
    check_population,
    check_time_parameters,
    to_finite_float,
)

_DEFAULTS = {
    "N": 10000,
    "beta": 0.4,
    "sigma": 0.2,
    "gamma": 0.05,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.02,
    "deltaH": 0.05,
    "alpha": 0.1,
    "E0": 5,
    "I0": 5,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

_RATE_KEYS = (
    "beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha"
)


class IsolationSEIRModel:
    """SEIR model with susceptible and exposed isolation and hospital treatment."""

    def __init__(self, config):
        cfg = {**_DEFAULTS, **(config or {})}
        self.N = check_population(cfg["N"])
        for key in _RATE_KEYS:
            setattr(self, key, check_non_negative(key, cfg[key]))
        self.E0 = check_non_negative("E0", cfg["E0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.Sq0 = check_non_negative("Sq0", cfg["Sq0"])
        self.Eq0 = check_non_negative("Eq0", cfg["Eq0"])
        self.H0 = check_non_negative("H0", cfg["H0"])
        self.R0 = check_non_negative("R0", cfg["R0"])
        if cfg.get("S0") is None:
            self.S0 = self.N - (self.E0 + self.I0 + self.Sq0 + self.Eq0 + self.H0 + self.R0)
        else:
            self.S0 = to_finite_float("S0", cfg["S0"])
        check_initial_conditions(
            self.N,
            {
                "S0": self.S0, "E0": self.E0, "I0": self.I0, "Sq0": self.Sq0,
                "Eq0": self.Eq0, "H0": self.H0, "R0": self.R0,
            },
        )
        self.days, self.dt = check_time_parameters(cfg["days"], cfg["dt"])
        self.time = np.arange(self.days + 1)
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def _rhs(self, y):
        """Right-hand side of the seven-state system."""
        S, E, I, Sq, Eq, H, _ = y
        infection = self.beta * S * I / self.N
        q_s = self.q * S * I
        q_e = self.q * E * I
        release = self.lambda_val * Sq
        onset = self.sigma * E
        eq_onset = self.alpha * Eq
        eq_recover = self.gamma * Eq
        hosp = self.deltaI * I
        rec_i = self.gammaI * I
        rec_h = self.deltaH * H
        dS = -infection - q_s + release
        dE = infection - onset - q_e
        dSq = q_s - release
        dEq = q_e - eq_onset - eq_recover
        dI = onset + eq_onset - hosp - rec_i
        dH = hosp - rec_h
        dR = rec_i + rec_h + eq_recover
        return np.array([dS, dE, dI, dSq, dEq, dH, dR])

    def solve_ode(self):
        """Integrate the system; sets attributes S, E, I, Sq, Eq, H, R (daily arrays)."""
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        traj = rk4_integrate(self._rhs, y0, self.days, self.dt)
        self.S = traj[:, 0]
        self.E = traj[:, 1]
        self.I = traj[:, 2]
        self.Sq = traj[:, 3]
        self.Eq = traj[:, 4]
        self.H = traj[:, 5]
        self.R = traj[:, 6]
