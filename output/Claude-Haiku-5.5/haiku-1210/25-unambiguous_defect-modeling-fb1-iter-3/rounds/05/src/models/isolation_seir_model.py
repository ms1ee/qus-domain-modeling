"""Seven-state SEIR model with isolation and hospitalisation.

States: S, E, I, Sq (susceptible in isolation), Eq (exposed in isolation),
H (hospitalised), R (removed).

Transitions (rates are per day):
    S  -> E   beta * S * I / N           (infection)
    S  -> Sq  q * S                      (susceptible isolation)
    Sq -> S   lambda_val * Sq            (release from isolation)
    E  -> I   sigma * E                  (onset of infectiousness)
    E  -> Eq  alpha * E                  (exposed isolation)
    Eq -> H   deltaH * Eq                (hospitalisation of isolated exposed)
    I  -> H   deltaI * I                 (hospitalisation)
    I  -> R   gamma * I                  (recovery)
    H  -> R   gammaI * H                 (recovery in hospital)
A rate of 0 disables the corresponding transition.
"""

import numpy as np

from config import DEFAULT_CONFIG
from models.ode_solver import rk4_integrate
from utils import get_logger
from validation import (
    check_conservation,
    check_nonnegative_series,
    check_total_population,
    require_nonnegative,
    require_positive,
    to_float,
    validate_time_settings,
)

logger = get_logger(__name__)

RATE_NAMES = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
              "lambda_val", "deltaH", "alpha")
STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation measures."""

    def __init__(self, config=None):
        """Create the model from a configuration dict (defaults used if None)."""
        cfg = dict(DEFAULT_CONFIG["isolation_seir"])
        user = dict(config or {})
        cfg.update(user)
        if "S0" not in user:
            cfg["S0"] = (cfg["N"] - cfg["E0"] - cfg["I0"] - cfg["Sq0"]
                         - cfg["Eq0"] - cfg["H0"] - cfg["R0"])
        self.N = cfg["N"]
        for name in RATE_NAMES:
            setattr(self, name, cfg[name])
        self.S0 = cfg["S0"]
        self.E0 = cfg["E0"]
        self.I0 = cfg["I0"]
        self.Sq0 = cfg["Sq0"]
        self.Eq0 = cfg["Eq0"]
        self.H0 = cfg["H0"]
        self.R0 = cfg["R0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self.time = None
        self.S = self.E = self.I = None
        self.Sq = self.Eq = self.H = self.R = None
        self.solution = None
        self.validate()

    def validate(self):
        """Validate every parameter and initial condition."""
        self.N = require_positive("N", self.N)
        for name in RATE_NAMES:
            setattr(self, name, require_nonnegative(name, getattr(self, name)))
        self.S0 = require_nonnegative("S0", self.S0)
        self.E0 = require_nonnegative("E0", self.E0)
        self.I0 = require_nonnegative("I0", self.I0)
        self.Sq0 = require_nonnegative("Sq0", self.Sq0)
        self.Eq0 = require_nonnegative("Eq0", self.Eq0)
        self.H0 = require_nonnegative("H0", self.H0)
        self.R0 = require_nonnegative("R0", self.R0)
        check_total_population(self.N, {
            "S0": self.S0, "E0": self.E0, "I0": self.I0, "Sq0": self.Sq0,
            "Eq0": self.Eq0, "H0": self.H0, "R0": self.R0,
        })
        self.days = validate_time_settings(self.days, self.dt)
        self.dt = to_float("dt", self.dt)

    def solve_ode(self):
        """Integrate the seven-state system.

        Sets the attributes time, S, E, I, Sq, Eq, H, R (numpy arrays with one
        value per day) and the full trajectory in ``solution``.
        """
        self.validate()
        N = self.N
        beta, sigma, gamma = self.beta, self.sigma, self.gamma
        q, delta_i, gamma_i = self.q, self.deltaI, self.gammaI
        lam, delta_h, alpha = self.lambda_val, self.deltaH, self.alpha

        def rhs(y):
            s_v, e_v, i_v, sq_v, eq_v, h_v, _ = y
            infection = beta * s_v * i_v / N
            to_sq = q * s_v
            from_sq = lam * sq_v
            progress = sigma * e_v
            to_eq = alpha * e_v
            eq_to_h = delta_h * eq_v
            i_to_h = delta_i * i_v
            i_recover = gamma * i_v
            h_recover = gamma_i * h_v
            return np.array([
                -infection - to_sq + from_sq,
                infection - progress - to_eq,
                progress - i_to_h - i_recover,
                to_sq - from_sq,
                to_eq - eq_to_h,
                i_to_h + eq_to_h - h_recover,
                i_recover + h_recover,
            ])

        y0 = np.array([self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0],
                      dtype=float)
        trajectory = rk4_integrate(rhs, y0, self.days, self.dt)
        self.solution = trajectory
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = trajectory[:, 0].copy()
        self.E = trajectory[:, 1].copy()
        self.I = trajectory[:, 2].copy()
        self.Sq = trajectory[:, 3].copy()
        self.Eq = trajectory[:, 4].copy()
        self.H = trajectory[:, 5].copy()
        self.R = trajectory[:, 6].copy()
        check_nonnegative_series("isolation SEIR", trajectory)
        check_conservation("isolation SEIR", [trajectory[:, k] for k in range(7)], N)

    def get_states(self):
        """Return the last solution as a dict of arrays (call solve_ode first)."""
        if self.solution is None:
            raise ValueError("solve_ode() must be called before get_states()")
        states = {"time": self.time}
        for index, name in enumerate(STATE_NAMES):
            states[name] = self.solution[:, index].copy()
        return states
