"""Improved SEIR model with isolation mechanisms.

The model has seven compartments:
    S   susceptible
    E   exposed (latent, not yet infectious)
    I   infectious
    Sq  susceptible in isolation (quarantine)
    Eq  exposed in isolation
    H   hospitalised
    R   recovered

Transition channels (rates per day; a rate of 0 disables that channel):
    S  -> E   beta * S * I / N           (infection)
    S  -> Sq  q * S                      (isolation rate q)
    Sq -> S   alpha * Sq                 (release from isolation)
    E  -> I   sigma * E                  (incubation end)
    E  -> Eq  lambda_val * E             (exposed isolation)
    Eq -> R   gamma * Eq                 (recovery of isolated exposed)
    I  -> H   deltaI * I                 (hospitalisation)
    I  -> R   gammaI * I                 (recovery of infectious)
    H  -> R   deltaH * H                 (hospital discharge / recovery)
"""

import logging

import numpy as np

from models.numerics import rk4_integrate
from models.validation import (
    check_initial_conditions,
    check_population,
    check_result_consistency,
    check_time_parameters,
    require_nonnegative,
    require_rate,
)

logger = logging.getLogger(__name__)

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.05,
    "alpha": 0.1,
    "S0": None,   # None -> N minus all other initial compartments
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
    """Seven-compartment SEIR model with susceptible, exposed and hospital states."""

    STATE_NAMES = STATE_NAMES

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        self.N = check_population(cfg["N"])
        self.beta = require_nonnegative("transmission rate beta", cfg["beta"])
        self.sigma = require_nonnegative("incubation-to-infection rate sigma", cfg["sigma"])
        self.gamma = require_nonnegative("recovery rate gamma", cfg["gamma"])
        self.q = require_rate("isolation rate q", cfg["q"], 1.0)
        self.deltaI = require_nonnegative("hospitalization rate deltaI", cfg["deltaI"])
        self.gammaI = require_nonnegative("recovery rate gammaI", cfg["gammaI"])
        self.lambda_val = require_nonnegative("exposed isolation rate lambda_val", cfg["lambda_val"])
        self.deltaH = require_nonnegative("hospital discharge rate deltaH", cfg["deltaH"])
        self.alpha = require_nonnegative("isolation release rate alpha", cfg["alpha"])

        self.E0 = require_nonnegative("initial exposed count E0", cfg["E0"])
        self.I0 = require_nonnegative("initial infectious count I0", cfg["I0"])
        self.Sq0 = require_nonnegative("initial isolated susceptible count Sq0", cfg["Sq0"])
        self.Eq0 = require_nonnegative("initial isolated exposed count Eq0", cfg["Eq0"])
        self.H0 = require_nonnegative("initial hospitalised count H0", cfg["H0"])
        self.R0 = require_nonnegative("initial recovered count R0", cfg["R0"])
        if cfg["S0"] is None:
            self.S0 = self.N - (self.E0 + self.I0 + self.Sq0 + self.Eq0 + self.H0 + self.R0)
        else:
            self.S0 = require_nonnegative("initial susceptible count S0", cfg["S0"])
        check_initial_conditions(self.N, {
            "S0": self.S0, "E0": self.E0, "I0": self.I0, "Sq0": self.Sq0,
            "Eq0": self.Eq0, "H0": self.H0, "R0": self.R0,
        })
        self.days, self.dt = check_time_parameters(cfg["days"], cfg["dt"])
        self._y0 = np.array([self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0],
                            dtype=float)

        # State arrays, populated by solve_ode()
        self.time = None
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def _derivative(self, t, y):
        """Right-hand side of the seven-state model."""
        S, E, I, Sq, Eq, H, R = y
        infection = self.beta * S * I / self.N
        isolate_s = self.q * S
        release_sq = self.alpha * Sq
        progression = self.sigma * E
        isolate_e = self.lambda_val * E
        recover_eq = self.gamma * Eq
        hospitalise = self.deltaI * I
        recover_i = self.gammaI * I
        discharge_h = self.deltaH * H

        dS = -infection - isolate_s + release_sq
        dE = infection - progression - isolate_e
        dI = progression - hospitalise - recover_i
        dSq = isolate_s - release_sq
        dEq = isolate_e - recover_eq
        dH = hospitalise - discharge_h
        dR = recover_eq + recover_i + discharge_h
        return np.array([dS, dE, dI, dSq, dEq, dH, dR])

    def solve_ode(self):
        """Integrate the model and store the daily arrays as attributes.

        Sets the attributes S, E, I, Sq, Eq, H, R and time.

        Returns
        -------
        dict
            The same arrays keyed by state name (plus "time").
        """
        traj = rk4_integrate(self._derivative, self._y0, self.days, self.dt)
        self.time = np.arange(self.days + 1)
        for index, name in enumerate(STATE_NAMES):
            setattr(self, name, traj[:, index].copy())
        result = {name: getattr(self, name) for name in STATE_NAMES}
        result["time"] = self.time
        for issue in check_result_consistency(result, self.N, list(STATE_NAMES)):
            logger.warning("isolation SEIR result consistency: %s", issue)
        return result

    def run_simulation(self):
        """Alias of :meth:`solve_ode` returning the result dictionary."""
        return self.solve_ode()
