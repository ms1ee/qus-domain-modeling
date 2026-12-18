"""Improved SEIR model with isolation of susceptible and exposed people and hospital care.

States: S (susceptible), E (exposed), I (infectious), Sq (susceptible in isolation),
Eq (exposed in isolation), H (hospitalised), R (removed).

Transitions (rates are per day):
    1. S  -> E   beta * S * I / N            (infection)
    2. E  -> I   sigma * E                   (progression to infectious)
    3. I  -> R   gamma * I                   (recovery without hospital care)
    4. S  -> Sq  q * S                       (isolation of susceptibles)
    5. E  -> Eq  q * E                       (isolation of exposed)
    6. I  -> H   deltaI * I                  (hospitalisation)
    7. H  -> R   gammaI * H                  (recovery in hospital)
Extra transitions (disabled when their rate is 0):
    Sq -> S      lambda_val * Sq             (release of isolated susceptibles)
    Eq -> E      alpha * Eq                  (release of isolated exposed)
    Eq -> H      deltaH * Eq                 (isolated exposed people become hospitalised)
"""

import numpy as np

from models.common import integrate_rk4, require_integer, require_non_negative

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.6,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.02,
    "deltaH": 0.05,
    "alpha": 0.05,
    "S0": 9990,
    "E0": 0,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}

INITIAL_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation and hospital treatment."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = require_integer("N", cfg["N"], minimum=1)
        self.beta = require_non_negative("beta", cfg["beta"])
        self.sigma = require_non_negative("sigma", cfg["sigma"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.q = require_non_negative("q", cfg["q"])
        self.deltaI = require_non_negative("deltaI", cfg["deltaI"])
        self.gammaI = require_non_negative("gammaI", cfg["gammaI"])
        self.lambda_val = require_non_negative("lambda_val", cfg["lambda_val"])
        self.deltaH = require_non_negative("deltaH", cfg["deltaH"])
        self.alpha = require_non_negative("alpha", cfg["alpha"])
        initial = [require_non_negative(key, cfg[key]) for key in INITIAL_KEYS]
        self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0 = initial
        if sum(initial) > self.N:
            raise ValueError("sum of initial compartments must not exceed N")
        self.days = require_integer("days", cfg["days"], minimum=1)
        self.dt = cfg["dt"]
        self.initial_state = np.array(initial, dtype=float)
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def solve_ode(self):
        """Integrate the model and set the attributes S, E, I, Sq, Eq, H, R and time.

        Each attribute is a numpy array with one value per day (length days + 1).
        """
        population = float(self.N)
        beta, sigma, gamma = self.beta, self.sigma, self.gamma
        q, delta_i, gamma_i = self.q, self.deltaI, self.gammaI
        lam, delta_h, alpha = self.lambda_val, self.deltaH, self.alpha

        def rhs(y):
            s, e, i, sq, eq, h, _ = y
            f_se = beta * s * i / population       # infection
            f_ei = sigma * e                       # progression
            f_ir = gamma * i                       # recovery
            f_ssq = q * s                          # isolate susceptible
            f_eeq = q * e                          # isolate exposed
            f_ih = delta_i * i                     # hospitalise infectious
            f_hr = gamma_i * h                     # recover in hospital
            f_sqs = lam * sq                       # release isolated susceptible
            f_eqe = alpha * eq                     # release isolated exposed
            f_eqh = delta_h * eq                   # isolated exposed hospitalised
            return np.array([
                -f_se - f_ssq + f_sqs,
                f_se - f_ei - f_eeq + f_eqe,
                f_ei - f_ir - f_ih,
                f_ssq - f_sqs,
                f_eeq - f_eqe - f_eqh,
                f_ih + f_eqh - f_hr,
                f_ir + f_hr,
            ])

        out = integrate_rk4(rhs, self.initial_state, self.days, self.dt)
        self.time = np.arange(self.days + 1)
        self.S = out[:, 0].copy()
        self.E = out[:, 1].copy()
        self.I = out[:, 2].copy()
        self.Sq = out[:, 3].copy()
        self.Eq = out[:, 4].copy()
        self.H = out[:, 5].copy()
        self.R = out[:, 6].copy()

    def to_dict(self):
        """Return the solved trajectories as a dict (solves the ODE if needed)."""
        if self.S is None:
            self.solve_ode()
        return {
            "time": self.time, "N": self.N, "S": self.S, "E": self.E, "I": self.I,
            "Sq": self.Sq, "Eq": self.Eq, "H": self.H, "R": self.R,
        }
