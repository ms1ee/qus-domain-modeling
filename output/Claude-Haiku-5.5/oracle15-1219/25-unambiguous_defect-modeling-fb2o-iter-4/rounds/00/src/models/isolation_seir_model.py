"""Seven-compartment SEIR model with isolation (quarantine) and hospitalization.

Compartments: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalized) and R (removed).

Transitions (per-day rates):
    S  -> E   beta * S * I / N     (infection by infectious individuals)
    S  -> Sq  q * S                (susceptibles placed in isolation)
    Sq -> S   lambda_val * Sq      (release from isolation)
    E  -> I   sigma * E            (incubation ends)
    E  -> Eq  alpha * E            (exposed isolation)
    Eq -> H   sigma * Eq           (isolated exposed become ill, hospitalized)
    I  -> H   deltaI * I           (hospitalization)
    I  -> R   gammaI * I           (recovery without hospitalization)
    H  -> R   deltaH * H           (recovery from hospital)
A rate of 0 disables the corresponding transition.
The recovery rate ``gamma`` is used by the standard SEIR baseline
(see ``baseline_seir_config``) for the before/after isolation comparison.
"""

import numpy as np

from ._common import (
    build_config,
    integrate_daily,
    require_integer,
    require_number,
    require_split,
    steps_per_day,
)
from .seir_model import SEIRModel  # noqa: F401  (documented baseline model)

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
    "alpha": 0.1,
    "S0": 9989,
    "E0": 10,
    "I0": 1,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
             "lambda_val", "deltaH", "alpha")
INITIAL_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


def isolation_rhs(p):
    """Return dy/dt for y = [S, E, I, Sq, Eq, H, R] given parameter dict ``p``."""
    population = p["N"]
    beta, sigma, gamma = p["beta"], p["sigma"], p["gamma"]
    q, delta_i, gamma_i = p["q"], p["deltaI"], p["gammaI"]
    lam, delta_h, alpha = p["lambda_val"], p["deltaH"], p["alpha"]

    def rhs(y):
        s, e, i, sq, eq, h, _ = y
        infection = beta * s * i / population
        to_quarantine = q * s
        release = lam * sq
        progress_e = sigma * e
        isolate_e = alpha * e
        progress_eq = sigma * eq
        hospitalize = delta_i * i
        recover_i = gamma_i * i
        recover_h = delta_h * h
        return np.array([
            -infection - to_quarantine + release,
            infection - progress_e - isolate_e,
            progress_e - hospitalize - recover_i,
            to_quarantine - release,
            isolate_e - progress_eq,
            hospitalize + progress_eq - recover_h,
            recover_i + recover_h,
        ])

    return rhs


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation and hospital treatment.

    After ``solve_ode()`` the arrays S, E, I, Sq, Eq, H, R (one value per
    day, including day 0) and ``time`` are available as attributes.
    """

    def __init__(self, config=None):
        cfg = build_config(DEFAULT_CONFIG, config)
        for key in RATE_KEYS + INITIAL_KEYS + ("N", "days", "dt"):
            setattr(self, key, cfg[key])
        self.S = self.E = self.I = None
        self.Sq = self.Eq = self.H = self.R = None
        self.time = None
        self._validate()

    def _validate(self):
        """Check rates, initial conditions and their sum against N."""
        self.N = require_number("N", self.N, 0, strict=True)
        for key in RATE_KEYS:
            setattr(self, key, require_number(key, getattr(self, key), 0))
        for key in INITIAL_KEYS:
            setattr(self, key, require_number(key, getattr(self, key), 0))
        self.days = require_integer("days", self.days, 1)
        steps_per_day(self.dt)
        self.dt = require_number("dt", self.dt, 0, strict=True)
        require_split(self.N, {k: getattr(self, k) for k in INITIAL_KEYS})

    def _params(self):
        return {k: getattr(self, k) for k in ("N",) + RATE_KEYS}

    def solve_ode(self):
        """Integrate the model and set the state arrays as attributes."""
        self._validate()
        y0 = [getattr(self, k) for k in INITIAL_KEYS]
        traj = integrate_daily(isolation_rhs(self._params()), y0, self.days, self.dt)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
        self.time = np.arange(self.days + 1)

    def as_dict(self):
        """Return the solved trajectories as a dictionary of arrays."""
        if self.S is None:
            self.solve_ode()
        return {"time": self.time, "S": self.S, "E": self.E, "I": self.I,
                "Sq": self.Sq, "Eq": self.Eq, "H": self.H, "R": self.R}

    def baseline_seir_config(self):
        """Configuration of the standard SEIR model without isolation.

        Isolated compartments are merged back into their unisolated
        counterparts, and contact_rate=1 so that the force of infection
        equals beta * S * I / N as in this model.
        """
        return {
            "N": self.N,
            "beta": self.beta,
            "sigma": self.sigma,
            "gamma": self.gamma,
            "contact_rate": 1.0,
            "S0": self.S0 + self.Sq0,
            "E0": self.E0 + self.Eq0,
            "I0": self.I0 + self.H0,
            "R0": self.R0,
            "days": self.days,
            "dt": self.dt,
        }
