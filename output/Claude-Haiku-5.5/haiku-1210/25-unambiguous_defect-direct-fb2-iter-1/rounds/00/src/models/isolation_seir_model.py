"""Seven-state SEIR model with isolation and hospitalisation.

States: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised infectious), R (removed).

Transitions (rate conventions per day):
    1. S  -> E   beta * S * I / N            (infection)
    2. S  -> Sq  q * S * I                   (contact-based isolation of susceptibles)
    3. Sq -> S   alpha * Sq                  (release from isolation, optional)
    4. E  -> I   sigma * E                   (symptom onset / infectiousness)
    5. E  -> Eq  lambda_val * E              (exposed isolation, optional)
    6. I  -> H   deltaI * I                  (hospitalisation)
    7. I  -> R   gamma * I                   (recovery of non-hospitalised cases)
    8. H  -> R   gammaI * H                  (hospital recovery / discharge)
    9. Eq -> R   deltaH * Eq                 (clearance of isolated exposed, optional)

Rates ``lambda_val``, ``deltaH`` and ``alpha`` set to 0 disable their transitions.
"""

from __future__ import annotations

import numpy as np

from models.ode_utils import rk4_integrate
from validation import (check_compartments, check_days, check_dt,
                        check_nonnegative, check_positive, merge_config)

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.5,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.05,
    "alpha": 0.02,
    "S0": None,
    "E0": 0,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation, see module docstring."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.sigma = check_nonnegative("sigma", cfg["sigma"])
        self.gamma = check_nonnegative("gamma", cfg["gamma"])
        self.q = check_nonnegative("q", cfg["q"])
        self.deltaI = check_nonnegative("deltaI", cfg["deltaI"])
        self.gammaI = check_nonnegative("gammaI", cfg["gammaI"])
        self.lambda_val = check_nonnegative("lambda_val", cfg["lambda_val"])
        self.deltaH = check_nonnegative("deltaH", cfg["deltaH"])
        self.alpha = check_nonnegative("alpha", cfg["alpha"])

        self.E0 = check_nonnegative("E0", cfg["E0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.Sq0 = check_nonnegative("Sq0", cfg["Sq0"])
        self.Eq0 = check_nonnegative("Eq0", cfg["Eq0"])
        self.H0 = check_nonnegative("H0", cfg["H0"])
        self.R0 = check_nonnegative("R0", cfg["R0"])
        if cfg.get("S0") is None:
            self.S0 = (self.N - self.E0 - self.I0 - self.Sq0
                       - self.Eq0 - self.H0 - self.R0)
        else:
            self.S0 = check_nonnegative("S0", cfg["S0"])
        check_compartments(self.N, S=self.S0, E=self.E0, I=self.I0,
                           Sq=self.Sq0, Eq=self.Eq0, H=self.H0, R=self.R0)
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])

        self.time = None
        self.S = self.E = self.I = None
        self.Sq = self.Eq = self.H = self.R = None

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, rec = y
        n = self.N
        infection = self.beta * s * i / n            # S -> E
        quarantine_s = self.q * s * i                # S -> Sq
        release = self.alpha * sq                    # Sq -> S
        onset = self.sigma * e                       # E -> I
        quarantine_e = self.lambda_val * e           # E -> Eq
        hospitalise = self.deltaI * i                # I -> H
        recover_i = self.gamma * i                   # I -> R
        discharge = self.gammaI * h                  # H -> R
        clear_eq = self.deltaH * eq                  # Eq -> R

        d_s = -infection - quarantine_s + release
        d_e = infection - onset - quarantine_e
        d_i = onset - hospitalise - recover_i
        d_sq = quarantine_s - release
        d_eq = quarantine_e - clear_eq
        d_h = hospitalise - discharge
        d_r = recover_i + discharge + clear_eq
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self) -> None:
        """Integrate the system and set the attributes S, E, I, Sq, Eq, H, R, time."""
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        traj = rk4_integrate(self._rhs, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = traj[:, 0]
        self.E = traj[:, 1]
        self.I = traj[:, 2]
        self.Sq = traj[:, 3]
        self.Eq = traj[:, 4]
        self.H = traj[:, 5]
        self.R = traj[:, 6]

    def results(self) -> dict:
        """Return the solved trajectories as a dictionary (calls solve_ode if needed)."""
        if self.S is None:
            self.solve_ode()
        return {
            "time": self.time, "S": self.S, "E": self.E, "I": self.I,
            "Sq": self.Sq, "Eq": self.Eq, "H": self.H, "R": self.R,
        }
