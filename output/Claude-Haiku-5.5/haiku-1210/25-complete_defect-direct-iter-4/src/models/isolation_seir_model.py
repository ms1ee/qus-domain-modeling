"""SEIR model with isolation mechanisms and hospital treatment.

Seven compartments: S, E, I, Sq (isolated susceptibles), Eq (isolated
exposed), H (hospitalised) and R. The transitions are:

    S  -> E   beta * S * I / N     (infection)
    S  -> Sq  q * S                (isolation of susceptibles)
    E  -> I   sigma * E            (onset of infectiousness)
    E  -> Eq  gamma * E            (isolation of exposed individuals)
    I  -> H   deltaI * I           (hospitalisation)
    I  -> R   gammaI * I           (recovery without hospitalisation)
    H  -> R   deltaH * H           (recovery in hospital)
    Sq -> S   lambda_val * Sq      (release of isolated susceptibles)
    Eq -> E   alpha * Eq           (release of isolated exposed individuals)

A rate of zero disables the corresponding transition.
"""

from __future__ import annotations

import numpy as np

from .common import (check_population, get_float, merge_config,
                     rk4_integrate, validate_days, validate_dt)

COMPARTMENTS = ("S", "E", "I", "Sq", "Eq", "H", "R")

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.5,
    "sigma": 0.2,
    "gamma": 0.01,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.0,
    "deltaH": 0.05,
    "alpha": 0.0,
    "S0": None,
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
    """Seven-state SEIR model with isolation and hospitalisation."""

    def __init__(self, config):
        """Create the model.

        Args:
            config: Mapping with keys N, beta, sigma, gamma, q, deltaI,
                gammaI, lambda_val, deltaH, alpha, S0, E0, I0, Sq0, Eq0, H0,
                R0, days, dt. Missing values use ``DEFAULT_CONFIG``; S0
                defaults to the remainder of N.

        Raises:
            ValueError: On invalid or inconsistent parameters.
        """
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = get_float(cfg, "N", minimum=0, strict=True)
        self.beta = get_float(cfg, "beta", minimum=0)
        self.sigma = get_float(cfg, "sigma", minimum=0)
        self.gamma = get_float(cfg, "gamma", minimum=0)
        self.q = get_float(cfg, "q", minimum=0)
        self.deltaI = get_float(cfg, "deltaI", minimum=0)
        self.gammaI = get_float(cfg, "gammaI", minimum=0)
        self.lambda_val = get_float(cfg, "lambda_val", minimum=0)
        self.deltaH = get_float(cfg, "deltaH", minimum=0)
        self.alpha = get_float(cfg, "alpha", minimum=0)
        self.E0 = get_float(cfg, "E0", minimum=0)
        self.I0 = get_float(cfg, "I0", minimum=0)
        self.Sq0 = get_float(cfg, "Sq0", minimum=0)
        self.Eq0 = get_float(cfg, "Eq0", minimum=0)
        self.H0 = get_float(cfg, "H0", minimum=0)
        self.R_init = get_float(cfg, "R0", minimum=0)
        if cfg.get("S0") is None:
            cfg["S0"] = (self.N - self.E0 - self.I0 - self.Sq0
                         - self.Eq0 - self.H0 - self.R_init)
        self.S0 = get_float(cfg, "S0", minimum=0)
        check_population(self.N, self.S0, self.E0, self.I0, self.Sq0,
                         self.Eq0, self.H0, self.R_init)
        self.days = validate_days(cfg["days"])
        validate_dt(cfg["dt"])
        self.dt = float(cfg["dt"])
        self.config = cfg

        # Result attributes, filled by solve_ode().
        self.time = None
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def _rhs(self, t, y):
        """Right-hand side of the seven-state system."""
        S, E, I, Sq, Eq, H, R = y
        infection = self.beta * S * I / self.N
        isolate_s = self.q * S
        release_sq = self.lambda_val * Sq
        isolate_e = self.gamma * E
        release_eq = self.alpha * Eq
        onset = self.sigma * E
        hospitalise = self.deltaI * I
        recover_i = self.gammaI * I
        recover_h = self.deltaH * H
        return np.array([
            -infection - isolate_s + release_sq,                 # S
            infection - onset - isolate_e + release_eq,          # E
            onset - hospitalise - recover_i,                     # I
            isolate_s - release_sq,                              # Sq
            isolate_e - release_eq,                              # Eq
            hospitalise - recover_h,                             # H
            recover_i + recover_h,                               # R
        ])

    def solve_ode(self):
        """Integrate the system and set the attributes S, E, I, Sq, Eq, H, R.

        Each attribute is a numpy array with one value per day (day 0 to
        ``days``).
        """
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0,
              self.R_init]
        y = rk4_integrate(self._rhs, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = y[:, 0].copy()
        self.E = y[:, 1].copy()
        self.I = y[:, 2].copy()
        self.Sq = y[:, 3].copy()
        self.Eq = y[:, 4].copy()
        self.H = y[:, 5].copy()
        self.R = y[:, 6].copy()

    def as_dict(self) -> dict:
        """Return the solved trajectories as a dictionary of arrays."""
        if self.S is None:
            self.solve_ode()
        return {
            "time": self.time, "S": self.S, "E": self.E, "I": self.I,
            "Sq": self.Sq, "Eq": self.Eq, "H": self.H, "R": self.R,
        }
