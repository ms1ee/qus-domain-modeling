"""Seven-state SEIR model with isolation and hospital treatment.

Compartments: S (susceptible), E (exposed), I (infectious), Sq (isolated
susceptible), Eq (isolated exposed), H (hospitalised), R (removed).

Transitions (rates per day):
    S  -> E    beta * S * I / N          (infection)
    S  -> Sq   q * S                     (susceptible isolation)
    Sq -> S    alpha * Sq                (release from isolation)
    E  -> I    sigma * E                 (symptom onset / infectiousness)
    E  -> Eq   lambda_val * E            (exposed isolation)
    Eq -> H    deltaH * Eq               (hospital treatment of isolated exposed)
    I  -> H    deltaI * I                (hospitalisation)
    I  -> R    gamma * I                 (community recovery)
    H  -> R    gammaI * H                (hospital recovery)

Setting a rate to 0 disables the corresponding transition.
"""

import numpy as np

from models.base import Model, integrate_ode, resolve_susceptible
from validation import (
    check_compartments,
    check_conservation,
    check_number,
    to_positive_int,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.5,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.1,
    "alpha": 0.02,
    "S0": None,
    "E0": 0.0,
    "I0": 1.0,
    "Sq0": 0.0,
    "Eq0": 0.0,
    "H0": 0.0,
    "R0": 0.0,
    "days": 70,
    "dt": 0.1,
}

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")


class IsolationSEIRModel(Model):
    """SEIR model extended with susceptible/exposed isolation and hospitalisation."""

    def __init__(self, config):
        cfg = {**DEFAULT_CONFIG, **(config or {})}
        days = to_positive_int(cfg["days"], "days")
        super().__init__("IsolationSEIR", days, cfg["dt"])
        self.N = check_number("N", cfg["N"], 0.0, strict_minimum=True)
        for key in RATE_KEYS:
            setattr(self, key, check_number(key, cfg[key], 0.0))
        self.E0 = check_number("E0", cfg["E0"], 0.0)
        self.I0 = check_number("I0", cfg["I0"], 0.0)
        self.Sq0 = check_number("Sq0", cfg["Sq0"], 0.0)
        self.Eq0 = check_number("Eq0", cfg["Eq0"], 0.0)
        self.H0 = check_number("H0", cfg["H0"], 0.0)
        self.R0_initial = check_number("R0", cfg["R0"], 0.0)
        self.S0 = resolve_susceptible(
            self.N,
            cfg["S0"],
            {
                "E": self.E0,
                "I": self.I0,
                "Sq": self.Sq0,
                "Eq": self.Eq0,
                "H": self.H0,
                "R": self.R0_initial,
            },
        )
        check_compartments(
            self.N,
            {
                "S": self.S0,
                "E": self.E0,
                "I": self.I0,
                "Sq": self.Sq0,
                "Eq": self.Eq0,
                "H": self.H0,
                "R": self.R0_initial,
            },
        )
        self.dt = self.timeStep
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None
        self.conservation_warnings = []

    def _rhs(self, _t, y):
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, r = np.clip(y, 0.0, None)
        infection = self.beta * s * i / self.N
        d_s = -infection - self.q * s + self.alpha * sq
        d_sq = self.q * s - self.alpha * sq
        d_e = infection - (self.sigma + self.lambda_val) * e
        d_eq = self.lambda_val * e - self.deltaH * eq
        d_i = self.sigma * e - (self.gamma + self.deltaI) * i
        d_h = self.deltaI * i + self.deltaH * eq - self.gammaI * h
        d_r = self.gamma * i + self.gammaI * h
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self):
        """Integrate the system and store daily arrays in the attributes
        S, E, I, Sq, Eq, H, R (and ``time``)."""
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0_initial]
        out = integrate_ode(self._rhs, y0, self.simulationDays, self.dt)
        out = np.clip(out, 0.0, None)
        self.time = np.arange(self.simulationDays + 1, dtype=float)
        self.S = out[:, 0]
        self.E = out[:, 1]
        self.I = out[:, 2]
        self.Sq = out[:, 3]
        self.Eq = out[:, 4]
        self.H = out[:, 5]
        self.R = out[:, 6]
        self.conservation_warnings = check_conservation(
            {"S": self.S, "E": self.E, "I": self.I, "Sq": self.Sq,
             "Eq": self.Eq, "H": self.H, "R": self.R},
            self.N,
            ["S", "E", "I", "Sq", "Eq", "H", "R"],
        )
