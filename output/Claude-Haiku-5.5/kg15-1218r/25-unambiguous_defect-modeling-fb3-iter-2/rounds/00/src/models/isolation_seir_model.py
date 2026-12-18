"""Seven-state SEIR model with isolation and hospitalization.

Compartments (state vector order):
    S, E, I, R, Sq (isolated susceptible), Eq (isolated exposed), H (hospitalized)

Transitions and rates:
    S  -> E   beta * S * I / N       infection
    E  -> I   sigma * E              onset of infectiousness
    S  -> Sq  q * S                  isolation of susceptibles
    E  -> Eq  q * E                  isolation of exposed individuals
    Sq -> S   lambda_val * Sq        release of isolated susceptibles
    Eq -> E   deltaH * Eq            release of isolated exposed individuals
    I  -> H   deltaI * I             hospitalization
    I  -> R   gammaI * I             recovery without hospitalization
    H  -> R   gamma * H              recovery in hospital
    R  -> S   alpha * R              waning immunity

A rate of 0 disables the corresponding transition.
"""

from __future__ import annotations

import numpy as np

from .ode_utils import integrate_rk4
from .validation import (check_days, check_dt, check_nonnegative,
                         check_population, check_positive)

REQUIRED_KEYS = ("N", "beta", "sigma", "gamma", "q", "deltaI", "gammaI",
                 "lambda_val", "deltaH", "alpha", "S0", "E0", "I0", "Sq0",
                 "Eq0", "H0", "R0", "days", "dt")


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation; solved with RK4 via ``solve_ode``."""

    def __init__(self, config):
        if config is None:
            raise ValueError("configuration dictionary is required")
        cfg = dict(config)
        missing = [key for key in REQUIRED_KEYS if key not in cfg]
        if missing:
            raise ValueError(f"missing configuration keys: {missing}")
        self.name = "IsolationSEIR"
        self.N = int(check_positive("N", cfg["N"]))
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.sigma = check_nonnegative("sigma", cfg["sigma"])
        self.gamma = check_nonnegative("gamma", cfg["gamma"])
        self.q = check_nonnegative("q", cfg["q"])
        self.deltaI = check_nonnegative("deltaI", cfg["deltaI"])
        self.gammaI = check_nonnegative("gammaI", cfg["gammaI"])
        self.lambda_val = check_nonnegative("lambda_val", cfg["lambda_val"])
        self.deltaH = check_nonnegative("deltaH", cfg["deltaH"])
        self.alpha = check_nonnegative("alpha", cfg["alpha"])
        self.S0 = check_nonnegative("S0", cfg["S0"])
        self.E0 = check_nonnegative("E0", cfg["E0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.Sq0 = check_nonnegative("Sq0", cfg["Sq0"])
        self.Eq0 = check_nonnegative("Eq0", cfg["Eq0"])
        self.H0 = check_nonnegative("H0", cfg["H0"])
        self.R0 = check_nonnegative("R0", cfg["R0"])
        check_population(self.N, {"S0": self.S0, "E0": self.E0, "I0": self.I0,
                                  "Sq0": self.Sq0, "Eq0": self.Eq0,
                                  "H0": self.H0, "R0": self.R0})
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        # Solution attributes, filled by solve_ode()
        self.time = None
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def _initial_state(self):
        """Initial state vector in the order S, E, I, R, Sq, Eq, H."""
        return [self.S0, self.E0, self.I0, self.R0, self.Sq0, self.Eq0, self.H0]

    def _derivatives(self, _t, y):
        """Right-hand side of the seven-state system."""
        S, E, I, R, Sq, Eq, H = y
        infection = self.beta * S * I / self.N
        onset = self.sigma * E
        s_isolation = self.q * S
        e_isolation = self.q * E
        hospitalization = self.deltaI * I
        natural_recovery = self.gammaI * I
        hospital_recovery = self.gamma * H
        s_release = self.lambda_val * Sq
        e_release = self.deltaH * Eq
        waning = self.alpha * R

        dS = -infection - s_isolation + s_release + waning
        dE = infection - onset - e_isolation + e_release
        dI = onset - hospitalization - natural_recovery
        dR = natural_recovery + hospital_recovery - waning
        dSq = s_isolation - s_release
        dEq = e_isolation - e_release
        dH = hospitalization - hospital_recovery
        return np.array([dS, dE, dI, dR, dSq, dEq, dH])

    def solve_ode(self) -> None:
        """Integrate the system and set attributes S, E, I, R, Sq, Eq, H and time."""
        trajectory = integrate_rk4(self._derivatives, self._initial_state(),
                                   self.days, self.dt)
        self.S = trajectory[:, 0]
        self.E = trajectory[:, 1]
        self.I = trajectory[:, 2]
        self.R = trajectory[:, 3]
        self.Sq = trajectory[:, 4]
        self.Eq = trajectory[:, 5]
        self.H = trajectory[:, 6]
        self.time = np.arange(self.days + 1, dtype=float)
