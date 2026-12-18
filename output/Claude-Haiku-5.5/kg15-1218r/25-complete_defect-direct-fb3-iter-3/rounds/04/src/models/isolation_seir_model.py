"""Improved SEIR model with isolation of susceptible and exposed individuals.

Seven compartments are tracked: S (susceptible), E (exposed), I (infectious),
Sq (isolated susceptible), Eq (isolated exposed), H (hospitalised) and R (removed).

Transitions:
    S  -> E   beta * S * I / N     (infection)
    S  -> Sq  q * S                (isolation of susceptibles)
    Sq -> S   lambda_val * Sq      (release of isolated susceptibles)
    E  -> I   sigma * E            (onset of infectiousness)
    E  -> Eq  alpha * E            (isolation of exposed individuals)
    Eq -> E   deltaH * Eq          (release of isolated exposed individuals)
    Eq -> I   sigma * Eq           (isolated exposed individuals progress)
    I  -> R   gamma * I            (recovery without hospital treatment)
    I  -> H   deltaI * I           (hospitalisation)
    H  -> R   gammaI * H           (recovery in hospital)

A rate of zero disables the corresponding transition.
"""

import numpy as np

from models._checks import (
    check_days,
    check_dt,
    check_nonnegative,
    check_population_split,
    check_positive,
    merge_config,
)
from models.ode_utils import integrate_daily

COMPARTMENTS = ("S", "E", "I", "Sq", "Eq", "H", "R")

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.05,
    "alpha": 0.02,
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
    """Seven-compartment SEIR model with isolation and hospital treatment."""

    def __init__(self, config):
        cfg = merge_config(DEFAULT_CONFIG, config)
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
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])

        self.initial = {
            "S": check_nonnegative("S0", cfg["S0"]),
            "E": check_nonnegative("E0", cfg["E0"]),
            "I": check_nonnegative("I0", cfg["I0"]),
            "Sq": check_nonnegative("Sq0", cfg["Sq0"]),
            "Eq": check_nonnegative("Eq0", cfg["Eq0"]),
            "H": check_nonnegative("H0", cfg["H0"]),
            "R": check_nonnegative("R0", cfg["R0"]),
        }
        check_population_split(self.N, self.initial)

        self.time = None
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def _rhs(self, y):
        """Right-hand side of the seven-compartment system; y follows COMPARTMENTS."""
        s, e, i, sq, eq, h, r = y
        infection = self.beta * s * i / self.N
        iso_s = self.q * s
        rel_s = self.lambda_val * sq
        prog_e = self.sigma * e
        iso_e = self.alpha * e
        rel_e = self.deltaH * eq
        prog_q = self.sigma * eq
        recovery = self.gamma * i
        hospitalisation = self.deltaI * i
        hospital_recovery = self.gammaI * h

        d_s = -infection - iso_s + rel_s
        d_e = infection - prog_e - iso_e + rel_e
        d_i = prog_e + prog_q - recovery - hospitalisation
        d_sq = iso_s - rel_s
        d_eq = iso_e - rel_e - prog_q
        d_h = hospitalisation - hospital_recovery
        d_r = recovery + hospital_recovery
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self):
        """Integrate the system and store one value per day in the attributes."""
        y0 = [self.initial[name] for name in COMPARTMENTS]
        traj = integrate_daily(self._rhs, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
