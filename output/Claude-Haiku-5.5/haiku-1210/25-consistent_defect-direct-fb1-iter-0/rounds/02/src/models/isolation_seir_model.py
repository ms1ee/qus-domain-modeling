"""Improved SEIR model with isolation of susceptible, exposed and infectious people.

State vector: S, E, I, R, Sq (isolated susceptible), Eq (isolated exposed), H (hospitalised).

Transitions (rates are per day):
    S  -> E   beta * S * I / N            (infection)
    S  -> Sq  q * S                       (susceptible isolation)
    Sq -> S   lambda_val * Sq             (release from isolation, optional)
    E  -> I   sigma * E                   (onset of infectiousness)
    E  -> Eq  alpha * E                   (exposed isolation, optional)
    Eq -> H   deltaH * Eq                 (hospital admission of isolated exposed, optional)
    I  -> H   deltaI * I                  (hospitalisation)
    I  -> R   gamma * I                   (recovery)
    H  -> R   gammaI * H                  (recovery in hospital)
A rate of 0 disables the corresponding transition.
"""

import numpy as np

from .common import (
    check_non_negative,
    check_population,
    check_positive,
    check_time_parameters,
    merge_config,
    rk4_integrate,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.01,
    "deltaH": 0.05,
    "alpha": 0.05,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")
INITIAL_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


class IsolationSEIRModel:
    """Seven-compartment SEIR model with isolation and hospital treatment."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        for key in RATE_KEYS:
            setattr(self, key, check_non_negative(key, cfg[key]))
        for key in INITIAL_KEYS:
            setattr(self, key, check_non_negative(key, cfg[key]))
        check_population(
            self.N,
            S=self.S0, E=self.E0, I=self.I0, Sq=self.Sq0,
            Eq=self.Eq0, H=self.H0, R=self.R0,
        )
        self.days, self.dt = check_time_parameters(cfg["days"], cfg["dt"])
        # Results, populated by solve_ode().
        self.S = self.E = self.I = self.R = None
        self.Sq = self.Eq = self.H = None
        self.time = None

    def _deriv(self, y):
        """Right-hand side of the seven-state system."""
        S, E, I, R, Sq, Eq, H = y
        infection = self.beta * S * I / self.N
        isolate_s = self.q * S
        release_s = self.lambda_val * Sq
        isolate_e = self.alpha * E
        hosp_from_eq = self.deltaH * Eq
        dS = -infection - isolate_s + release_s
        dE = infection - self.sigma * E - isolate_e
        dI = self.sigma * E - self.deltaI * I - self.gamma * I
        dR = self.gamma * I + self.gammaI * H
        dSq = isolate_s - release_s
        dEq = isolate_e - hosp_from_eq
        dH = self.deltaI * I + hosp_from_eq - self.gammaI * H
        return np.array([dS, dE, dI, dR, dSq, dEq, dH])

    def solve_ode(self):
        """Integrate the system and store daily results in the attributes
        S, E, I, R, Sq, Eq, H and time (numpy arrays of length days + 1)."""
        y0 = [self.S0, self.E0, self.I0, self.R0, self.Sq0, self.Eq0, self.H0]
        out = rk4_integrate(self._deriv, y0, self.days, self.dt)
        self.S = out[:, 0].copy()
        self.E = out[:, 1].copy()
        self.I = out[:, 2].copy()
        self.R = out[:, 3].copy()
        self.Sq = out[:, 4].copy()
        self.Eq = out[:, 5].copy()
        self.H = out[:, 6].copy()
        self.time = np.arange(self.days + 1, dtype=float)
