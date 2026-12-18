"""SEIR model with isolation measures and hospital treatment (seven states).

States: S (susceptible), E (exposed), I (infectious), R (removed),
Sq (isolated susceptible), Eq (isolated exposed), H (hospitalised).

Transitions (rates are per day):
    S  -> E   beta * S * I / N         infection
    S  -> Sq  q * S                    isolation of susceptibles
    Sq -> S   lambda_val * Sq          release from isolation
    E  -> I   sigma * E                onset of infectiousness
    E  -> Eq  alpha * E                exposed isolation
    Eq -> I   sigma * Eq               onset of infectiousness while isolated
    Eq -> R   gamma * Eq               clearance of isolated exposed individuals
    I  -> H   deltaI * I               hospitalisation
    I  -> R   gammaI * I               recovery without hospitalisation
    H  -> R   deltaH * H               discharge from hospital
A rate of 0 disables the corresponding transition.
"""

import numpy as np

from .numerics import (merge_config, require_days, require_non_negative,
                       require_positive, rk4_integrate)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.6,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.05,
    "alpha": 0.2,
    "S0": 9980,
    "E0": 10,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation and hospitalisation."""

    def __init__(self, config=None):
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
        self.S0 = require_non_negative("S0", cfg["S0"])
        self.E0 = require_non_negative("E0", cfg["E0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.Sq0 = require_non_negative("Sq0", cfg["Sq0"])
        self.Eq0 = require_non_negative("Eq0", cfg["Eq0"])
        self.H0 = require_non_negative("H0", cfg["H0"])
        self.R0 = require_non_negative("R0", cfg["R0"])
        total = (self.S0 + self.E0 + self.I0 + self.Sq0
                 + self.Eq0 + self.H0 + self.R0)
        if abs(total - self.N) > 1e-6 * self.N:
            raise ValueError(f"initial states sum to {total}, expected N={self.N}")
        self.days = require_days(cfg["days"])
        self.dt = require_positive("dt", cfg["dt"])
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = self.E = self.I = None
        self.Sq = self.Eq = self.H = self.R = None

    def _derivative(self, y):
        """Right-hand side for the state vector [S, E, I, R, Sq, Eq, H]."""
        s, e, i, r, sq, eq, h = y
        infection = self.beta * s * i / self.N
        isolate_s = self.q * s
        release_s = self.lambda_val * sq
        progress_e = self.sigma * e
        isolate_e = self.alpha * e
        progress_eq = self.sigma * eq
        hospitalise = self.deltaI * i
        recover_i = self.gammaI * i
        discharge = self.deltaH * h
        recover_eq = self.gamma * eq
        return np.array([
            -infection - isolate_s + release_s,
            infection - progress_e - isolate_e,
            progress_e + progress_eq - hospitalise - recover_i,
            recover_i + discharge + recover_eq,
            isolate_s - release_s,
            isolate_e - progress_eq - recover_eq,
            hospitalise - discharge,
        ])

    def solve_ode(self):
        """Integrate the model and store daily arrays in S, E, I, Sq, Eq, H, R."""
        y0 = [self.S0, self.E0, self.I0, self.R0, self.Sq0, self.Eq0, self.H0]
        states = rk4_integrate(self._derivative, y0, self.days, self.dt)
        self.S = states[:, 0]
        self.E = states[:, 1]
        self.I = states[:, 2]
        self.R = states[:, 3]
        self.Sq = states[:, 4]
        self.Eq = states[:, 5]
        self.H = states[:, 6]

    def to_dict(self):
        """Return the solved trajectories as a dictionary (solves if necessary)."""
        if self.S is None:
            self.solve_ode()
        return {
            "time": self.time,
            "S": self.S, "E": self.E, "I": self.I, "R": self.R,
            "Sq": self.Sq, "Eq": self.Eq, "H": self.H,
        }
