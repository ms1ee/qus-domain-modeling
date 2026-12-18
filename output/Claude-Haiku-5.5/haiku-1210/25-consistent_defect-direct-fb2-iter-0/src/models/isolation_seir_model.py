"""Improved SEIR model with isolation mechanisms (seven states).

States: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised) and R.

Transitions (rates per day):
    S  -> E   : beta * S * I / N                (infection)
    S  -> Sq  : q * S                           (isolation of susceptibles)
    Sq -> S   : alpha * Sq                      (release from isolation)
    E  -> I   : sigma * E                       (onset of infectiousness)
    E  -> Eq  : lambda_val * E                  (isolation of exposed)
    Eq -> I   : deltaH * Eq                     (isolated exposed become infectious)
    I  -> H   : deltaI * I                      (hospitalisation)
    I  -> R   : gamma * I                       (recovery without hospital)
    H  -> R   : gammaI * H                      (recovery in hospital)

A rate of 0 disables the corresponding transition.
"""

import numpy as np

from models.integrator import rk4_integrate
from models.validation import (
    check_initial,
    check_population,
    check_rate,
    check_time,
    check_totals,
    raise_if_errors,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.02,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.1,
    "deltaH": 0.1,
    "alpha": 0.02,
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

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")
RATE_NAMES = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
              "lambda_val", "deltaH", "alpha")
INITIAL_NAMES = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


def validate_isolation_parameters(config):
    """Return a list of parameter errors (empty if valid)."""
    errors = []
    n_ok = check_population(config["N"], errors)
    rates_ok = all([check_rate(name, config[name], errors) for name in RATE_NAMES])
    init_ok = all([check_initial(name, config[name], errors) for name in INITIAL_NAMES])
    check_time(config["days"], config["dt"], errors)
    if n_ok and init_ok:
        check_totals(config["N"], {name: config[name] for name in INITIAL_NAMES}, errors)
    _ = rates_ok
    return errors


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation, solved with RK4."""

    def __init__(self, config):
        self.config = dict(DEFAULT_CONFIG)
        if config:
            self.config.update(config)
        raise_if_errors(validate_isolation_parameters(self.config), "isolation SEIR")
        c = self.config
        self.N = float(c["N"])
        self.beta = float(c["beta"])
        self.sigma = float(c["sigma"])
        self.gamma = float(c["gamma"])
        self.q = float(c["q"])
        self.deltaI = float(c["deltaI"])
        self.gammaI = float(c["gammaI"])
        self.lambda_val = float(c["lambda_val"])
        self.deltaH = float(c["deltaH"])
        self.alpha = float(c["alpha"])
        self.days = int(c["days"])
        self.dt = float(c["dt"])
        self.initial_state = np.array([float(c[name]) for name in INITIAL_NAMES])
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def _rhs(self, y):
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, _ = y
        f_se = self.beta * s * i / self.N      # S -> E
        f_s_sq = self.q * s                    # S -> Sq
        f_sq_s = self.alpha * sq               # Sq -> S
        f_ei = self.sigma * e                  # E -> I
        f_e_eq = self.lambda_val * e           # E -> Eq
        f_eq_i = self.deltaH * eq              # Eq -> I
        f_ih = self.deltaI * i                 # I -> H
        f_ir = self.gamma * i                  # I -> R
        f_hr = self.gammaI * h                 # H -> R
        d_s = -f_se - f_s_sq + f_sq_s
        d_e = f_se - f_ei - f_e_eq
        d_i = f_ei + f_eq_i - f_ih - f_ir
        d_sq = f_s_sq - f_sq_s
        d_eq = f_e_eq - f_eq_i
        d_h = f_ih - f_hr
        d_r = f_ir + f_hr
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self):
        """Integrate the system and set the attributes S, E, I, Sq, Eq, H, R."""
        raise_if_errors(validate_isolation_parameters(self.config), "isolation SEIR")
        traj = rk4_integrate(self._rhs, self.initial_state, self.days, self.dt)
        # Clip tiny negative round-off values produced by the integrator.
        traj = np.maximum(traj, 0.0)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
