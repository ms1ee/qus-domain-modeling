"""Seven-state SEIR model with isolation and hospital treatment.

States (in order): S, E, I, Sq, Eq, H, R
    S   susceptible            Sq  susceptible in isolation
    E   exposed (incubating)   Eq  exposed in isolation
    I   infectious             H   hospitalised
    R   removed (recovered)

Transitions and per-day flow terms:
    S  -> E    beta * S * I / N          (infection)
    S  -> Sq   q * S                     (isolation of susceptibles)
    Sq -> S    lambda_val * Sq           (release from isolation)
    E  -> I    sigma * E                 (progression to infectious)
    E  -> Eq   alpha * E                 (exposed isolation)
    Eq -> H    deltaH * Eq               (isolated exposed sent to hospital)
    I  -> R    gamma * I                 (recovery)
    I  -> H    deltaI * I                (hospitalisation)
    H  -> R    gammaI * H                (recovery in hospital)

Only infectious individuals transmit. A rate of zero disables that transition.
"""

import numpy as np

from models.base import merge_config, rk4_integrate
from validation import (
    require_non_negative,
    require_population_split,
    require_positive,
    require_positive_int,
    require_time_step,
)

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.01,
    "deltaH": 0.1,
    "alpha": 0.2,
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


def no_isolation_config(config=None):
    """Return a copy of ``config`` with every isolation-related rate disabled.

    This gives the baseline ("before isolation") scenario used in the
    comparison chart.
    """
    cfg = merge_config(DEFAULT_CONFIG, config)
    cfg.update({"q": 0.0, "alpha": 0.0, "deltaH": 0.0, "lambda_val": 0.0,
                "deltaI": 0.0, "gammaI": 0.0})
    return cfg


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation and hospitalisation."""

    def __init__(self, config):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.name = "IsolationSEIR"
        self.N = require_positive_int("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.sigma = require_positive("sigma", cfg["sigma"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.q = require_non_negative("q", cfg["q"])
        self.delta_i = require_non_negative("deltaI", cfg["deltaI"])
        self.gamma_i = require_non_negative("gammaI", cfg["gammaI"])
        self.lambda_val = require_non_negative("lambda_val", cfg["lambda_val"])
        self.delta_h = require_non_negative("deltaH", cfg["deltaH"])
        self.alpha = require_non_negative("alpha", cfg["alpha"])
        # Aliases matching the domain-model vocabulary.
        self.isolation_rate = self.q
        self.hospitalization_rate = self.delta_i
        self.recovery_rate_isolated = self.gamma_i

        self.days = require_positive_int("days", cfg["days"])
        self.dt = require_time_step("dt", cfg["dt"])

        initial = {
            "S": cfg["S0"], "E": cfg["E0"], "I": cfg["I0"], "Sq": cfg["Sq0"],
            "Eq": cfg["Eq0"], "H": cfg["H0"], "R": cfg["R0"],
        }
        require_population_split(self.N, initial)
        self.initial_state = np.array([float(initial[name]) for name in STATE_NAMES])

        # Results populated by solve_ode().
        self.time = None
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def _derivative(self, y):
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, r = y
        infection = self.beta * s * i / self.N
        q_flow = self.q * s
        release = self.lambda_val * sq
        e_to_i = self.sigma * e
        e_to_q = self.alpha * e
        eq_to_h = self.delta_h * eq
        i_recovery = self.gamma * i
        i_hospital = self.delta_i * i
        h_recovery = self.gamma_i * h

        d_s = -infection - q_flow + release
        d_e = infection - e_to_i - e_to_q
        d_i = e_to_i - i_recovery - i_hospital
        d_sq = q_flow - release
        d_eq = e_to_q - eq_to_h
        d_h = i_hospital + eq_to_h - h_recovery
        d_r = i_recovery + h_recovery
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self):
        """Integrate the system and store one value per day in the attributes.

        Sets the attributes S, E, I, Sq, Eq, H, R and time. Also returns the
        results dictionary produced by :meth:`results`.
        """
        trajectory = rk4_integrate(self._derivative, self.initial_state, self.days, self.dt)
        self.time = np.arange(self.days + 1)
        self.S = trajectory[:, 0].copy()
        self.E = trajectory[:, 1].copy()
        self.I = trajectory[:, 2].copy()
        self.Sq = trajectory[:, 3].copy()
        self.Eq = trajectory[:, 4].copy()
        self.H = trajectory[:, 5].copy()
        self.R = trajectory[:, 6].copy()
        return self.results()

    def results(self):
        """Return the solved trajectories as a dictionary of numpy arrays."""
        if self.time is None:
            raise ValueError("solve_ode() must be called before reading results")
        return {
            "time": self.time, "S": self.S, "E": self.E, "I": self.I,
            "Sq": self.Sq, "Eq": self.Eq, "H": self.H, "R": self.R,
        }
