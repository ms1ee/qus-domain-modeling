"""Improved SEIR model with isolation mechanisms (seven compartments).

Compartments
    S   susceptible
    E   exposed (latent, not infectious)
    I   infectious
    Sq  susceptible in isolation (quarantined)
    Eq  exposed in isolation
    H   hospitalised
    R   recovered

Transitions (flow = rate * source compartment(s))
    S  -> E   beta * S * I / N         infection
    E  -> I   sigma * E                 becoming infectious
    S  -> Sq  q * S * I                 contact-driven isolation of susceptibles
    E  -> Eq  q * E * I                 contact-driven isolation of exposed
    I  -> H   deltaI * I                hospitalisation
    I  -> R   gammaI * I                recovery without hospitalisation
    H  -> R   gamma * H                 recovery of hospitalised patients
    Sq -> S   lambda_val * Sq           release from isolation
    Eq -> I   deltaH * Eq               isolated exposed progress to infectious
    Eq -> R   alpha * Eq                isolated exposed clear the infection

Auxiliary rates (``lambda_val``, ``deltaH``, ``alpha``) disable their
transition when set to 0.
"""

import numpy as np

from ._validation import (
    check_initial_total,
    merge_config,
    require_days,
    require_non_negative,
    require_positive,
)
from .integrator import integrate_daily

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.1,
    "alpha": 0.05,
    "S0": None,   # default: N - E0 - I0 - Sq0 - Eq0 - H0 - R0
    "E0": 0,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")


class IsolationSEIRModel:
    """Seven-compartment SEIR model with isolation and hospitalisation."""

    def __init__(self, config):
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

        self.E0 = require_non_negative("E0", cfg["E0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.Sq0 = require_non_negative("Sq0", cfg["Sq0"])
        self.Eq0 = require_non_negative("Eq0", cfg["Eq0"])
        self.H0 = require_non_negative("H0", cfg["H0"])
        self.R0 = require_non_negative("R0", cfg["R0"])
        if cfg["S0"] is None:
            s0_value = self.N - (
                self.E0 + self.I0 + self.Sq0 + self.Eq0 + self.H0 + self.R0
            )
        else:
            s0_value = cfg["S0"]
        self.S0 = require_non_negative("S0", s0_value)
        check_initial_total(
            self.S0 + self.E0 + self.I0 + self.Sq0 + self.Eq0 + self.H0 + self.R0,
            self.N,
            "initial compartments",
        )
        self.days = require_days("days", cfg["days"])
        self.dt = require_positive("dt", cfg["dt"])

        # Result attributes, populated by solve_ode().
        self.time = None
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def _derivative(self, y):
        """Right-hand side of the seven-state system (mass-conserving)."""
        s, e, i, sq, eq, h, r = y
        n = self.N

        f_se = self.beta * s * i / n          # S -> E
        f_ei = self.sigma * e                 # E -> I
        f_s_sq = self.q * s * i               # S -> Sq
        f_e_eq = self.q * e * i               # E -> Eq
        f_ih = self.deltaI * i                # I -> H
        f_ir = self.gammaI * i                # I -> R
        f_hr = self.gamma * h                 # H -> R
        f_sq_s = self.lambda_val * sq         # Sq -> S
        f_eq_i = self.deltaH * eq             # Eq -> I
        f_eq_r = self.alpha * eq              # Eq -> R

        return np.array([
            -f_se - f_s_sq + f_sq_s,                       # S
            f_se - f_ei - f_e_eq,                          # E
            f_ei + f_eq_i - f_ih - f_ir,                   # I
            f_s_sq - f_sq_s,                               # Sq
            f_e_eq - f_eq_i - f_eq_r,                      # Eq
            f_ih - f_hr,                                   # H
            f_ir + f_hr + f_eq_r,                          # R
        ])

    def solve_ode(self):
        """Integrate the system and store daily results as attributes.

        Sets ``time``, ``S``, ``E``, ``I``, ``Sq``, ``Eq``, ``H`` and ``R``
        as numpy arrays with one value per day (day 0 .. days).
        """
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        result = integrate_daily(self._derivative, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = result[:, 0].copy()
        self.E = result[:, 1].copy()
        self.I = result[:, 2].copy()
        self.Sq = result[:, 3].copy()
        self.Eq = result[:, 4].copy()
        self.H = result[:, 5].copy()
        self.R = result[:, 6].copy()
