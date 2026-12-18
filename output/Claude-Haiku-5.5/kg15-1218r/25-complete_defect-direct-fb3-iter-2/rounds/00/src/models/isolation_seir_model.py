"""Improved SEIR model with isolation mechanisms (seven states).

States: S (susceptible), E (exposed), I (infectious), Sq (susceptible in
isolation), Eq (exposed in isolation), H (hospitalised), R (recovered).

Transitions (rate per day):
    S  -> E   beta * S * I / N     infection
    E  -> I   sigma * E            onset of infectiousness
    I  -> R   gamma * I            recovery
    I  -> H   deltaI * I           hospitalisation
    H  -> R   gammaI * H           recovery in hospital
    S  -> Sq  q * S                susceptible isolation
    Sq -> S   lambda_val * Sq      release from susceptible isolation
    E  -> Eq  alpha * E            exposed isolation
    Eq -> H   deltaH * Eq          isolated exposed individuals become hospitalised

A rate of 0 disables the corresponding transition.
"""

import numpy as np

from models.common import (check_population, check_rates, check_time, get_float,
                           merge_config, rk4_integrate)

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
             "lambda_val", "deltaH", "alpha")
INITIAL_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.02,
    "deltaH": 0.1,
    "alpha": 0.1,
    "S0": 9999,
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
    """Seven-state SEIR model with susceptible and exposed isolation and hospital care."""

    def __init__(self, config=None):
        self.config = merge_config(DEFAULT_CONFIG, config)
        cfg = self.config
        self.N = get_float(cfg, "N")
        self.rates = {key: get_float(cfg, key) for key in RATE_KEYS}
        self.initial = {key: get_float(cfg, key) for key in INITIAL_KEYS}
        self.dt = get_float(cfg, "dt")
        self.days = check_time(get_float(cfg, "days"), self.dt)
        self._validate()
        self.time = np.arange(self.days + 1, dtype=float)
        # Output arrays, filled by solve_ode()
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def _validate(self):
        """Check populations and all transition rates."""
        check_population(self.N, {k: self.initial[k] for k in INITIAL_KEYS})
        check_rates(self.rates)

    def _derivative(self, y):
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, r = y
        p = self.rates
        infection = p["beta"] * s * i / self.N
        progression = p["sigma"] * e
        recovery = p["gamma"] * i
        hospitalisation = p["deltaI"] * i
        recovery_h = p["gammaI"] * h
        isolate_s = p["q"] * s
        release_sq = p["lambda_val"] * sq
        isolate_e = p["alpha"] * e
        eq_to_h = p["deltaH"] * eq
        return np.array([
            -infection - isolate_s + release_sq,
            infection - progression - isolate_e,
            progression - recovery - hospitalisation,
            isolate_s - release_sq,
            isolate_e - eq_to_h,
            hospitalisation + eq_to_h - recovery_h,
            recovery + recovery_h,
        ])

    def solve_ode(self):
        """Integrate the system and set the attributes S, E, I, Sq, Eq, H, R.

        Each attribute is a numpy array with one value per day from day 0 to
        ``days``.
        """
        y0 = [self.initial[key] for key in INITIAL_KEYS[:-1]]
        y0.append(self.initial["R0"])
        # INITIAL_KEYS order is S0, E0, I0, Sq0, Eq0, H0, R0 == STATE_NAMES order
        states = rk4_integrate(self._derivative, y0, self.days, self.dt)
        for index, name in enumerate(STATE_NAMES):
            setattr(self, name, states[:, index].copy())
