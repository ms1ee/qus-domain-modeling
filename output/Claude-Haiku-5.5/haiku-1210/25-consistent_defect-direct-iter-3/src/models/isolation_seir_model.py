"""Seven-compartment SEIR model with isolation measures.

Compartments: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised), R (removed).

Flows:
    S  -> E   : beta * S * I / N           (infection)
    S  -> Sq  : q * S * I                  (isolation of susceptibles, rate q)
    Sq -> S   : lambda_val * Sq            (release from isolation)
    E  -> I   : sigma * E                  (becoming infectious)
    E  -> Eq  : alpha * E                  (isolation of exposed individuals)
    Eq -> R   : deltaH * Eq                (discharge of isolated exposed)
    I  -> R   : gamma * I                  (recovery)
    I  -> H   : deltaI * I                 (hospitalisation)
    H  -> R   : gammaI * H                 (recovery in hospital)
A rate of 0 disables the corresponding flow.
"""

import numpy as np

from models.integrator import rk4_integrate
from utils import (
    check_conservation,
    check_days,
    check_dt,
    check_non_negative,
    check_population_split,
    check_positive,
    merge_config,
)

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.01,
    "deltaH": 0.02,
    "alpha": 0.005,
    "S0": 9990,
    "E0": 5,
    "I0": 5,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")
INITIAL_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


class IsolationSEIRModel:
    """SEIR model extended with susceptible/exposed isolation and hospitalisation."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_positive("N", cfg["N"])
        self.rates = {key: check_non_negative(key, cfg[key]) for key in RATE_KEYS}
        for key, value in self.rates.items():
            setattr(self, key, value)
        self.initial = {key: check_non_negative(key, cfg[key]) for key in INITIAL_KEYS}
        check_population_split(self.N, self.initial)
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None
        self.time = None

    def _derivative(self, y):
        """Right-hand side of the seven-compartment system."""
        s, e, i, sq, eq, h, _ = y
        n = self.N
        f_infection = self.beta * s * i / n
        f_iso_susceptible = self.q * s * i
        f_release = self.lambda_val * sq
        f_becomes_infectious = self.sigma * e
        f_iso_exposed = self.alpha * e
        f_discharge_eq = self.deltaH * eq
        f_recovery = self.gamma * i
        f_hospitalise = self.deltaI * i
        f_recovery_hosp = self.gammaI * h
        return np.array(
            [
                -f_infection - f_iso_susceptible + f_release,
                f_infection - f_becomes_infectious - f_iso_exposed,
                f_becomes_infectious - f_recovery - f_hospitalise,
                f_iso_susceptible - f_release,
                f_iso_exposed - f_discharge_eq,
                f_hospitalise - f_recovery_hosp,
                f_recovery + f_discharge_eq + f_recovery_hosp,
            ]
        )

    def solve_ode(self):
        """Integrate the system and set attributes S, E, I, Sq, Eq, H, R (daily arrays)."""
        y0 = [self.initial[k] for k in ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")]
        traj = rk4_integrate(self._derivative, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
        check_conservation(
            [self.S, self.E, self.I, self.Sq, self.Eq, self.H, self.R],
            self.N,
            "isolation SEIR",
        )
        return self.results()

    def results(self):
        """Return the last computed trajectories as a dict (call solve_ode first)."""
        if self.S is None:
            raise RuntimeError("solve_ode() must be called before results()")
        return {
            "time": self.time,
            "S": self.S,
            "E": self.E,
            "I": self.I,
            "Sq": self.Sq,
            "Eq": self.Eq,
            "H": self.H,
            "R": self.R,
        }
