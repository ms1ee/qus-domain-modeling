"""Seven-state SEIR model with isolation and hospitalisation.

States: S (susceptible), E (exposed), I (infectious), Sq (susceptible in
isolation), Eq (exposed in isolation), H (hospitalised) and R (removed).

Transitions and rates:
    S  -> E   beta*S*I/N          (infection)
    S  -> Sq  q*S                 (isolation of susceptibles)
    Sq -> S   lambda_val*Sq       (optional release, 0 disables)
    E  -> I   sigma*E             (progression)
    E  -> Eq  alpha*E             (isolation of exposed, 0 disables)
    Eq -> E   deltaH*Eq           (optional release, 0 disables)
    I  -> H   deltaI*I            (hospitalisation)
    I  -> R   gamma*I             (recovery)
    H  -> R   gammaI*H            (recovery from hospital)
"""

from __future__ import annotations

from typing import Dict, Optional

import numpy as np

from .numerics import (check_days, check_number, check_total, merge_config,
                       rk4_integrate)

DEFAULT_CONFIG = {
    "N": 58500000,
    "beta": 0.3,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.0,
    "deltaH": 0.0,
    "alpha": 0.05,
    "S0": None,          # None -> N minus the other initial states
    "E0": 0,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation measures."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_number("N", cfg["N"], 0.0, strict=True)
        self.beta = check_number("beta", cfg["beta"], 0.0)
        self.sigma = check_number("sigma", cfg["sigma"], 0.0)
        self.gamma = check_number("gamma (recovery rate)", cfg["gamma"], 0.0)
        self.q = check_number("q (isolation rate)", cfg["q"], 0.0)
        self.deltaI = check_number("deltaI (hospitalisation rate)",
                                   cfg["deltaI"], 0.0)
        self.gammaI = check_number("gammaI (hospital recovery rate)",
                                   cfg["gammaI"], 0.0)
        self.lambda_val = check_number("lambda_val", cfg["lambda_val"], 0.0)
        self.deltaH = check_number("deltaH", cfg["deltaH"], 0.0)
        self.alpha = check_number("alpha (exposed isolation rate)",
                                  cfg["alpha"], 0.0)
        self.E0 = check_number("E0", cfg["E0"], 0.0)
        self.I0 = check_number("I0", cfg["I0"], 0.0)
        self.Sq0 = check_number("Sq0", cfg["Sq0"], 0.0)
        self.Eq0 = check_number("Eq0", cfg["Eq0"], 0.0)
        self.H0 = check_number("H0", cfg["H0"], 0.0)
        self.R0 = check_number("R0 (initial recovered)", cfg["R0"], 0.0)
        s0 = cfg["S0"]
        if s0 is None:
            s0 = self.N - (self.E0 + self.I0 + self.Sq0 + self.Eq0
                           + self.H0 + self.R0)
        self.S0 = check_number("S0", s0, 0.0)
        self.days = check_days(cfg["days"])
        self.dt = check_number("dt", cfg["dt"], 0.0, strict=True)
        check_total(self.N, {"S0": self.S0, "E0": self.E0, "I0": self.I0,
                             "Sq0": self.Sq0, "Eq0": self.Eq0,
                             "H0": self.H0, "R0": self.R0})
        self.time: Optional[np.ndarray] = None
        self.S = self.E = self.I = None
        self.Sq = self.Eq = self.H = self.R = None

    def _derivatives(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, r = y
        infection = self.beta * s * i / self.N
        to_isolation_s = self.q * s
        release_sq = self.lambda_val * sq
        progression = self.sigma * e
        to_isolation_e = self.alpha * e
        release_eq = self.deltaH * eq
        hospitalisation = self.deltaI * i
        recovery_i = self.gamma * i
        recovery_h = self.gammaI * h
        return np.array([
            -infection - to_isolation_s + release_sq,
            infection - progression - to_isolation_e + release_eq,
            progression - hospitalisation - recovery_i,
            to_isolation_s - release_sq,
            to_isolation_e - release_eq,
            hospitalisation - recovery_h,
            recovery_i + recovery_h,
        ])

    def solve_ode(self) -> None:
        """Integrate the system and set the state attributes.

        Sets S, E, I, Sq, Eq, H, R and time as numpy arrays with one value
        per day (day 0..days).
        """
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        states = rk4_integrate(self._derivatives, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = states[:, 0]
        self.E = states[:, 1]
        self.I = states[:, 2]
        self.Sq = states[:, 3]
        self.Eq = states[:, 4]
        self.H = states[:, 5]
        self.R = states[:, 6]

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Run ``solve_ode`` and return all state arrays in a dict."""
        self.solve_ode()
        return self.as_dict()

    def as_dict(self) -> Dict[str, np.ndarray]:
        """Return the current state arrays keyed by state name."""
        if self.time is None:
            raise ValueError("call solve_ode() before reading results")
        result = {name: getattr(self, name) for name in STATE_NAMES}
        result["time"] = self.time
        return result
