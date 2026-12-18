"""Improved SEIR model with isolation mechanisms (seven states).

States: S (susceptible), E (exposed), I (infectious), Sq (isolated
susceptible), Eq (isolated exposed), H (hospitalised), R (removed).

Transitions (rates per day):
    S  -> E   beta * S * I / N        infection by infectious individuals only
    E  -> I   sigma * E               incubation ends
    I  -> R   gamma * I               recovery
    S  -> Sq  q * S                   susceptible isolation (PRD q)
    Sq -> S   lambda_val * Sq         release from isolation
    E  -> Eq  alpha * E               exposed isolation (isolated exposed do not infect)
    Eq -> I   deltaH * Eq             progression of isolated exposed to infectious
    I  -> H   deltaI * I              hospitalisation (PRD deltaI)
    H  -> R   gammaI * H              recovery of hospitalised cases (PRD gammaI)

A rate of 0 disables the corresponding transition (lambda_val, deltaH, alpha
and q may be zero).
"""

import numpy as np

from models.numerics import (check_population, merge_config, rk4_daily,
                             steps_per_day, validate_days, validate_non_negative,
                             validate_positive)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.25,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.01,
    "deltaH": 0.05,
    "alpha": 0.05,
    "S0": None,   # None -> N - (E0 + I0 + Sq0 + Eq0 + H0 + R0)
    "E0": 0,
    "I0": 1,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

_RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
              "lambda_val", "deltaH", "alpha")
_INIT_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


class IsolationSEIRModel:
    """Seven-state SEIR model with susceptible and exposed isolation."""

    def __init__(self, config=None):
        """Create the model from a config dict (see DEFAULT_CONFIG for keys)."""
        cfg = merge_config(DEFAULT_CONFIG, config)
        others = sum(cfg[k] for k in _INIT_KEYS[1:])
        if cfg["S0"] is None:
            cfg["S0"] = cfg["N"] - others
        self.config = cfg
        for key in ("N", "beta", "sigma", "gamma", "q", "deltaI", "gammaI",
                    "lambda_val", "deltaH", "alpha", "S0", "E0", "I0",
                    "Sq0", "Eq0", "H0", "R0", "days", "dt"):
            setattr(self, key, cfg[key])
        self._validate()
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def _validate(self):
        """Parameter validity checks; raises ValueError on invalid input."""
        validate_positive("N", self.N)
        for key in _RATE_KEYS:
            validate_non_negative(key, getattr(self, key))
        for key in _INIT_KEYS:
            validate_non_negative(key, getattr(self, key))
        check_population(sum(getattr(self, k) for k in _INIT_KEYS),
                         self.N, "sum of initial states")
        self.days = validate_days(self.days)
        steps_per_day(self.dt)

    def solve_ode(self):
        """Integrate the seven-state system and set the state attributes.

        Sets numpy arrays (one value per day, length days + 1) on the attributes
        S, E, I, Sq, Eq, H, R and the day index on `time`.
        """
        n_pop = self.N
        beta, sigma, gamma = self.beta, self.sigma, self.gamma
        q, delta_i, gamma_i = self.q, self.deltaI, self.gammaI
        lam, delta_h, alpha = self.lambda_val, self.deltaH, self.alpha

        def rhs(y):
            s_v, e_v, i_v, sq_v, eq_v, h_v, _ = y
            infection = beta * s_v * i_v / n_pop
            d_s = -infection - q * s_v + lam * sq_v
            d_e = infection - (sigma + alpha) * e_v
            d_i = sigma * e_v + delta_h * eq_v - (gamma + delta_i) * i_v
            d_sq = q * s_v - lam * sq_v
            d_eq = alpha * e_v - delta_h * eq_v
            d_h = delta_i * i_v - gamma_i * h_v
            d_r = gamma * i_v + gamma_i * h_v
            return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        out = rk4_daily(rhs, y0, self.days, self.dt)
        self.S = out[:, 0].copy()
        self.E = out[:, 1].copy()
        self.I = out[:, 2].copy()
        self.Sq = out[:, 3].copy()
        self.Eq = out[:, 4].copy()
        self.H = out[:, 5].copy()
        self.R = out[:, 6].copy()
        self.time = np.arange(self.days + 1, dtype=float)
