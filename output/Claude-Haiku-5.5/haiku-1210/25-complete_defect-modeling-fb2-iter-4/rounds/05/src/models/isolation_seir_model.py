"""Seven-state SEIR model with susceptible and exposed isolation.

States: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised), R.

Transitions (rates are per day):
    S  -> E   beta * S * I / N       infection
    S  -> Sq  q * S * I              isolation of susceptible contacts
    Sq -> S   alpha * Sq             release from isolation
    E  -> I   sigma * E              onset of infectiousness
    E  -> Eq  lambda_val * E         isolation of exposed individuals
    Eq -> E   deltaH * Eq            release from exposed isolation
    I  -> H   deltaI * I             hospitalisation
    I  -> R   gammaI * I             recovery without hospital
    H  -> R   gamma * H              recovery in hospital
A rate of 0 disables the corresponding transition. The system is advanced
with forward-Euler time stepping of size dt (default one day).
"""

import logging

import numpy as np

from models.base import EpidemicModel, require_positive

logger = logging.getLogger(__name__)

POSITIVE_KEYS = ("N", "beta", "sigma", "gamma")
NON_NEGATIVE_KEYS = ("q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")
COMPARTMENT_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")
REQUIRED_KEYS = POSITIVE_KEYS + NON_NEGATIVE_KEYS + COMPARTMENT_KEYS + (
    "days", "dt")


class IsolationSEIRModel(EpidemicModel):
    """Seven-state SEIR model with isolation and hospital treatment."""

    def __init__(self, config):
        if not isinstance(config, dict):
            raise ValueError("IsolationSEIRModel requires a configuration dict")
        missing = [key for key in REQUIRED_KEYS if key not in config]
        if missing:
            raise ValueError(f"missing configuration keys: {missing}")

        population = require_positive("N", config["N"])
        self.beta = require_positive("beta", config["beta"])
        self.sigma = require_positive("sigma", config["sigma"])
        self.gamma = require_positive("gamma", config["gamma"])
        self.q = require_positive("q", config["q"], allow_zero=True)
        self.delta_i = require_positive("deltaI", config["deltaI"], allow_zero=True)
        self.gamma_i = require_positive("gammaI", config["gammaI"], allow_zero=True)
        self.lambda_val = require_positive("lambda_val", config["lambda_val"],
                                           allow_zero=True)
        self.delta_h = require_positive("deltaH", config["deltaH"], allow_zero=True)
        self.alpha = require_positive("alpha", config["alpha"], allow_zero=True)

        initial = {key: require_positive(key, config[key], allow_zero=True)
                   for key in COMPARTMENT_KEYS}
        total = sum(initial.values())
        if abs(total - population) > 1e-6 * max(population, 1.0):
            logger.warning("initial compartments sum to %s, N is %s",
                           total, population)

        super().__init__("IsolationSEIR", population, config["days"], config["dt"])
        self.N = population
        self.initial_state = np.array([
            initial["S0"], initial["E0"], initial["I0"], initial["Sq0"],
            initial["Eq0"], initial["H0"], initial["R0"],
        ], dtype=float)

        # Results populated by solve_ode().
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None
        self.time = None
        self.trajectory = None

    def _deriv(self, y):
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, r = y
        f_se = self.beta * s * i / self.N
        f_s_sq = self.q * s * i
        f_sq_s = self.alpha * sq
        f_ei = self.sigma * e
        f_e_eq = self.lambda_val * e
        f_eq_e = self.delta_h * eq
        f_i_h = self.delta_i * i
        f_i_r = self.gamma_i * i
        f_h_r = self.gamma * h
        return np.array([
            -f_se - f_s_sq + f_sq_s,
            f_se - f_ei - f_e_eq + f_eq_e,
            f_ei - f_i_h - f_i_r,
            f_s_sq - f_sq_s,
            f_e_eq - f_eq_e,
            f_i_h - f_h_r,
            f_i_r + f_h_r,
        ])

    def solve_ode(self):
        """Advance the model and store each state as a numpy array."""
        traj = self.integrate_euler(self._deriv, self.initial_state)
        self.trajectory = traj
        self.time = self.time_axis()
        (self.S, self.E, self.I, self.Sq,
         self.Eq, self.H, self.R) = (traj[:, k].copy() for k in range(7))
