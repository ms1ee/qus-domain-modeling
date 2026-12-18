"""Seven-compartment SEIR model with isolation and hospitalisation.

Compartments: S, E, I, R, Sq (isolated susceptible), Eq (isolated exposed), H (hospital).

Transitions (rate in parentheses):
    S  -> E   infection            beta * S * I / N
    S  -> Sq  susceptible isolation q * S
    Sq -> S   release of isolates   lambda_val * Sq
    E  -> I   progression           sigma * E
    E  -> Eq  exposed isolation     q * E
    Eq -> I   isolated progression  alpha * Eq
    Eq -> R   clearance of isolates gammaI * Eq
    I  -> R   recovery              gamma * I
    I  -> H   hospitalisation       deltaI * I
    H  -> R   hospital discharge    deltaH * H

A rate of 0 disables the corresponding transition. Total population is conserved.
"""
from __future__ import annotations

import numpy as np

from models.numerics import integrate_daily
from models.validation import (
    check_initial_conditions,
    check_population,
    check_rate,
    check_time,
)

DEFAULT_CONFIG = {
    "N": 58500000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.05,
    "alpha": 0.1,
    "S0": 58499930,
    "E0": 50,
    "I0": 20,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.5,
}

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")
STATE_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


class IsolationSEIRModel:
    """Isolation SEIR model; ``solve_ode`` fills the state arrays as attributes."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        for key in DEFAULT_CONFIG:
            setattr(self, key, cfg[key])
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None
        self.validate_parameters()

    def validate_parameters(self):
        """Check all rates, initial conditions and time settings."""
        self.N = check_population(self.N)
        for key in RATE_KEYS:
            setattr(self, key, check_rate(key, getattr(self, key)))
        values = {key: getattr(self, key) for key in STATE_KEYS}
        checked = check_initial_conditions(self.N, values, require_total=True)
        for key in STATE_KEYS:
            setattr(self, key, checked[key])
        self.days, self.dt = check_time(self.days, self.dt)
        return True

    def solve_ode(self):
        """Integrate the seven-compartment system.

        Sets attributes S, E, I, Sq, Eq, H, R (numpy arrays, one value per day)
        and ``time``.
        """
        self.validate_parameters()
        n = self.N
        beta, sigma, gamma = self.beta, self.sigma, self.gamma
        q, delta_i, gamma_i = self.q, self.deltaI, self.gammaI
        lam, delta_h, alpha = self.lambda_val, self.deltaH, self.alpha

        def rhs(_t, y):
            s, e, i, r, sq, eq, h = y
            infection = beta * s * i / n
            s_to_sq = q * s
            sq_to_s = lam * sq
            e_to_i = sigma * e
            e_to_eq = q * e
            eq_to_i = alpha * eq
            eq_to_r = gamma_i * eq
            i_to_r = gamma * i
            i_to_h = delta_i * i
            h_to_r = delta_h * h
            return np.array([
                -infection - s_to_sq + sq_to_s,
                infection - e_to_i - e_to_eq,
                e_to_i + eq_to_i - i_to_r - i_to_h,
                i_to_r + h_to_r + eq_to_r,
                s_to_sq - sq_to_s,
                e_to_eq - eq_to_i - eq_to_r,
                i_to_h - h_to_r,
            ])

        y0 = [self.S0, self.E0, self.I0, self.R0, self.Sq0, self.Eq0, self.H0]
        out = integrate_daily(rhs, y0, self.days, self.dt)
        self.S = out[:, 0]
        self.E = out[:, 1]
        self.I = out[:, 2]
        self.R = out[:, 3]
        self.Sq = out[:, 4]
        self.Eq = out[:, 5]
        self.H = out[:, 6]
        self.time = np.arange(self.days + 1, dtype=float)
