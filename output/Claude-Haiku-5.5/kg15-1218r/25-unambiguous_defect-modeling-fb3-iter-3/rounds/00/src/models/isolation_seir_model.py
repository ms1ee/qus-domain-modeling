"""Improved SEIR model with isolation (quarantine) and hospitalisation.

Seven compartments: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised) and R. Transitions (rates per day):

    S  -> E   beta * S * I / N     infection
    S  -> Sq  q * S * I            isolation of susceptibles after contact
    Sq -> S   alpha * Sq           release from isolation
    E  -> I   sigma * E            onset of infectiousness
    E  -> Eq  lambda_val * E       isolation of exposed individuals
    Eq -> E   deltaH * Eq          release of isolated exposed individuals
    I  -> H   deltaI * I           hospitalisation
    I  -> R   gamma * I            natural recovery
    H  -> R   gammaI * H           recovery in hospital

A rate of 0 disables the corresponding transition.
"""

import numpy as np

from models.numerics import (
    integrate_rk4_daily,
    merge_config,
    require_days,
    require_initial_within_population,
    require_non_negative,
    require_positive,
    require_time_step,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.6,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.1,
    "alpha": 0.05,
    "S0": 9980,
    "E0": 10,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
             "lambda_val", "deltaH", "alpha")
INITIAL_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


def build_no_isolation_config(config=None):
    """Return a copy of ``config`` with all isolation-related transitions disabled.

    Used as the "before isolation" baseline of the comparison chart.
    """
    cfg = merge_config(DEFAULT_CONFIG, config)
    for key in ("q", "lambda_val", "deltaH", "alpha"):
        cfg[key] = 0.0
    return cfg


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation and hospital treatment."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive("N", cfg["N"])
        for key in RATE_KEYS:
            setattr(self, key, require_non_negative(key, cfg[key]))
        initial = {}
        for key in INITIAL_KEYS:
            initial[key] = require_non_negative(key, cfg[key])
            setattr(self, key, initial[key])
        require_initial_within_population(self.N, initial)
        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])
        # Results filled by solve_ode()
        self.time = None
        self.solution = None
        self.S = self.E = self.I = None
        self.Sq = self.Eq = self.H = self.R = None

    def solve_ode(self):
        """Integrate the seven-state system.

        Sets the attributes S, E, I, Sq, Eq, H, R (numpy arrays with one value per
        day from day 0 to ``days``) and ``time``.
        """
        def rhs(y):
            s, e, i, sq, eq, h, _ = y
            f_se = self.beta * s * i / self.N
            f_sq = self.q * s * i
            f_ei = self.sigma * e
            f_eeq = self.lambda_val * e
            f_ih = self.deltaI * i
            f_ir = self.gamma * i
            f_hr = self.gammaI * h
            f_sqs = self.alpha * sq
            f_eqe = self.deltaH * eq
            return np.array([
                -f_se - f_sq + f_sqs,
                f_se - f_ei - f_eeq + f_eqe,
                f_ei - f_ih - f_ir,
                f_sq - f_sqs,
                f_eeq - f_eqe,
                f_ih - f_hr,
                f_ir + f_hr,
            ])

        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        traj = integrate_rk4_daily(rhs, y0, self.days, self.dt)
        self.solution = traj
        self.time = np.arange(self.days + 1)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
