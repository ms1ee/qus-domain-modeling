"""Seven-compartment SEIR model with isolation and hospital treatment.

States: S (susceptible), E (exposed), I (infectious), Sq (susceptible in isolation),
Eq (exposed in isolation), H (hospitalised), R (removed).

Transitions (rates per day):
    S  -> E   beta*S*I/N     infection
    S  -> Sq  q*S            isolation of susceptibles
    Sq -> S   lambda_val*Sq  release from isolation
    E  -> I   sigma*E        onset of infectiousness
    E  -> Eq  alpha*E        isolation of exposed individuals
    Eq -> E   lambda_val*Eq  release from isolation
    I  -> H   deltaI*I       hospitalisation
    I  -> R   gammaI*I       natural recovery
    H  -> R   deltaH*H       discharge from hospital
A rate of zero disables the corresponding transition. The config key gamma is the
basic recovery rate used only for reporting beta/gamma.
"""

import numpy as np

from config import DEFAULT_ISOLATION_CONFIG
from models.common import (check_days, derive_susceptible, integrate_rk4,
                           merge_config, steps_per_day)
from validation import (check_nonnegative, check_positive,
                        check_population_balance)

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")
INITIAL_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


class IsolationSEIRModel:
    """Isolation SEIR model; call solve_ode() to compute the trajectories."""

    def __init__(self, config=None):
        user_config = {} if config is None else config
        cfg = merge_config(DEFAULT_ISOLATION_CONFIG, user_config)
        cfg = derive_susceptible(cfg, user_config, INITIAL_KEYS[1:])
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
        self.initial = {key: check_nonnegative(key, cfg[key]) for key in INITIAL_KEYS}
        check_population_balance(self.N, self.initial)
        self.initial_vector = np.array([self.initial[key] for key in INITIAL_KEYS])
        self.days = check_days(cfg["days"])
        self.dt = check_positive("dt", cfg["dt"])
        steps_per_day(self.dt)
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def basic_reproduction_number(self):
        """Return beta / gamma as a reporting value."""
        return self.beta / self.gamma

    def _derivatives(self, y):
        """Right-hand side for the seven-state system y = [S, E, I, Sq, Eq, H, R]."""
        s, e, i, sq, eq, h, _r = y
        new_infections = self.beta * s * i / self.N
        to_sq = self.q * s
        sq_release = self.lambda_val * sq
        progression = self.sigma * e
        to_eq = self.alpha * e
        eq_release = self.lambda_val * eq
        to_h = self.deltaI * i
        recover_i = self.gammaI * i
        h_discharge = self.deltaH * h
        return np.array([
            -new_infections - to_sq + sq_release,
            new_infections - progression - to_eq + eq_release,
            progression - to_h - recover_i,
            to_sq - sq_release,
            to_eq - eq_release,
            to_h - h_discharge,
            recover_i + h_discharge,
        ])

    def solve_ode(self):
        """Integrate the system and set the attributes S, E, I, Sq, Eq, H, R and time."""
        trajectory = integrate_rk4(self._derivatives, self.initial_vector,
                                   self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = trajectory[:, 0].copy()
        self.E = trajectory[:, 1].copy()
        self.I = trajectory[:, 2].copy()
        self.Sq = trajectory[:, 3].copy()
        self.Eq = trajectory[:, 4].copy()
        self.H = trajectory[:, 5].copy()
        self.R = trajectory[:, 6].copy()

    def results(self):
        """Return all state arrays and the time axis as a dictionary."""
        if self.R is None:
            self.solve_ode()
        return {
            "time": self.time.copy(),
            "S": self.S.copy(), "E": self.E.copy(), "I": self.I.copy(),
            "Sq": self.Sq.copy(), "Eq": self.Eq.copy(), "H": self.H.copy(),
            "R": self.R.copy(),
        }
