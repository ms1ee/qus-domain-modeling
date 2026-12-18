"""Seven-state SEIR model with susceptible isolation, exposed isolation and hospital treatment.

States: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised infectious) and R (removed).

Transitions (rates per day):
    S  -> E    beta * S * I / N         (infection)
    S  -> Sq   q * S * I                (isolation of susceptibles)
    Sq -> S    lambda_val * Sq          (release from isolation)
    E  -> I    sigma * E                (progression to infectious)
    E  -> Eq   alpha * E                (isolation of exposed)
    Eq -> R    gammaI * Eq              (isolated exposed clear the infection)
    I  -> H    deltaI * I               (hospitalisation)
    I  -> R    gamma * I                (recovery of infectious)
    H  -> R    deltaH * H               (discharge from hospital)

A rate of 0 disables the corresponding transition (lambda_val, deltaH, alpha
are the optional transitions; setting them to 0 removes them).
"""

import numpy as np

from models._common import (
    check_days,
    check_non_negative,
    check_population,
    check_positive,
    merge_config,
)
from models._integrator import check_time_step, integrate_daily

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.2,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.02,
    "alpha": 0.05,
    "S0": 9990,
    "E0": 0,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")


class IsolationSEIRModel:
    """SEIR model extended with isolation and hospital treatment compartments."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.sigma = check_non_negative("sigma", cfg["sigma"])
        self.gamma = check_non_negative("gamma", cfg["gamma"])
        self.q = check_non_negative("q", cfg["q"])
        self.deltaI = check_non_negative("deltaI", cfg["deltaI"])
        self.gammaI = check_non_negative("gammaI", cfg["gammaI"])
        self.lambda_val = check_non_negative("lambda_val", cfg["lambda_val"])
        self.deltaH = check_non_negative("deltaH", cfg["deltaH"])
        self.alpha = check_non_negative("alpha", cfg["alpha"])
        self.S0 = check_non_negative("S0", cfg["S0"])
        self.E0 = check_non_negative("E0", cfg["E0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.Sq0 = check_non_negative("Sq0", cfg["Sq0"])
        self.Eq0 = check_non_negative("Eq0", cfg["Eq0"])
        self.H0 = check_non_negative("H0", cfg["H0"])
        self.R0_init = check_non_negative("R0", cfg["R0"])
        self.days = check_days(cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        check_population(
            self.N,
            S=self.S0,
            E=self.E0,
            I=self.I0,
            Sq=self.Sq0,
            Eq=self.Eq0,
            H=self.H0,
            R=self.R0_init,
        )
        # Results, populated by solve_ode()
        self.time = None
        self.S = self.E = self.I = None
        self.Sq = self.Eq = self.H = self.R = None

    def _rhs(self, t, y):
        """Right-hand side of the seven-state system."""
        S, E, I, Sq, Eq, H, _ = y
        new_exposure = self.beta * S * I / self.N
        isolate_s = self.q * S * I
        release_s = self.lambda_val * Sq
        progression = self.sigma * E
        isolate_e = self.alpha * E
        release_e = self.gammaI * Eq
        hospitalisation = self.deltaI * I
        recovery_i = self.gamma * I
        discharge = self.deltaH * H

        dS = -new_exposure - isolate_s + release_s
        dE = new_exposure - progression - isolate_e
        dI = progression - hospitalisation - recovery_i
        dSq = isolate_s - release_s
        dEq = isolate_e - release_e
        dH = hospitalisation - discharge
        dR = recovery_i + discharge + release_e
        return np.array([dS, dE, dI, dSq, dEq, dH, dR])

    def solve_ode(self):
        """Integrate the system and set the attributes S, E, I, Sq, Eq, H, R.

        Each attribute is a numpy array with one value per day (day 0 to days).
        The results are also returned as a dictionary.
        """
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0_init]
        y = integrate_daily(self._rhs, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = y[:, 0].copy()
        self.E = y[:, 1].copy()
        self.I = y[:, 2].copy()
        self.Sq = y[:, 3].copy()
        self.Eq = y[:, 4].copy()
        self.H = y[:, 5].copy()
        self.R = y[:, 6].copy()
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
