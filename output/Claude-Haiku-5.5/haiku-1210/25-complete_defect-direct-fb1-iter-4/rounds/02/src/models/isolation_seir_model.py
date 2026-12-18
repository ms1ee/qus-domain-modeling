"""Seven-state SEIR model with isolation mechanisms.

States: S (susceptible), E (exposed), I (infectious), Sq (susceptible in
isolation), Eq (exposed in isolation), H (hospitalised), R (removed).

Transitions (rates per day):
    S  -> E   beta * S * I / N         infection
    S  -> Sq  q * S                    isolation of susceptibles
    Sq -> S   lambda_val * Sq          release from isolation
    E  -> I   sigma * E                progression to infectiousness
    E  -> Eq  q * E                    isolation of exposed people
    Eq -> I   deltaH * Eq              isolated exposed become infectious
    Eq -> S   alpha * Eq               release after negative screening
    I  -> H   deltaI * I               hospitalisation
    I  -> R   gamma * I                recovery without hospitalisation
    H  -> R   gammaI * H               recovery in hospital
A rate of zero disables the corresponding transition.
"""
import numpy as np
from scipy.integrate import odeint

from models.numerics import (check_nonnegative, check_population,
                             check_positive, check_time_settings,
                             steps_per_day)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.5,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.05,
    "alpha": 0.05,
    "S0": None,
    "E0": 0,
    "I0": 1,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

RATE_NAMES = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
              "lambda_val", "deltaH", "alpha")
STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")


class IsolationSEIRModel:
    """Seven-state SEIR model with susceptible and exposed isolation."""

    def __init__(self, config):
        if config is None:
            raise ValueError("config must be provided for IsolationSEIRModel")
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(dict(config))
        self.N = check_positive("N", cfg["N"])
        for name in RATE_NAMES:
            setattr(self, name, check_nonnegative(name, cfg[name]))
        self.E0 = check_nonnegative("E0", cfg["E0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.Sq0 = check_nonnegative("Sq0", cfg["Sq0"])
        self.Eq0 = check_nonnegative("Eq0", cfg["Eq0"])
        self.H0 = check_nonnegative("H0", cfg["H0"])
        self.R0 = check_nonnegative("R0", cfg["R0"])
        if cfg["S0"] is None:
            self.S0 = check_nonnegative(
                "S0", self.N - self.E0 - self.I0 - self.Sq0 - self.Eq0
                - self.H0 - self.R0)
        else:
            self.S0 = check_nonnegative("S0", cfg["S0"])
        check_population(self.N, {"S0": self.S0, "E0": self.E0,
                                  "I0": self.I0, "Sq0": self.Sq0,
                                  "Eq0": self.Eq0, "H0": self.H0,
                                  "R0": self.R0})
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])
        self.time = None
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def _rhs(self, state, _t):
        """Right-hand side of the seven-state system (odeint signature)."""
        s, e, i, sq, eq, h, r = state
        infection = self.beta * s * i / self.N
        s_to_sq = self.q * s
        sq_to_s = self.lambda_val * sq
        e_to_i = self.sigma * e
        e_to_eq = self.q * e
        eq_to_i = self.deltaH * eq
        eq_to_s = self.alpha * eq
        i_to_h = self.deltaI * i
        i_to_r = self.gamma * i
        h_to_r = self.gammaI * h

        d_s = -infection - s_to_sq + sq_to_s + eq_to_s
        d_e = infection - e_to_i - e_to_eq
        d_i = e_to_i + eq_to_i - i_to_h - i_to_r
        d_sq = s_to_sq - sq_to_s
        d_eq = e_to_eq - eq_to_i - eq_to_s
        d_h = i_to_h - h_to_r
        d_r = i_to_r + h_to_r
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self):
        """Integrate the system and store daily arrays in the model attributes.

        Sets S, E, I, Sq, Eq, H, R (one value per day, day 0..days) and time.
        """
        n_sub = steps_per_day(self.dt)
        t_fine = np.linspace(0.0, float(self.days), self.days * n_sub + 1)
        y0 = np.array([self.S0, self.E0, self.I0, self.Sq0, self.Eq0,
                       self.H0, self.R0], dtype=float)
        solution = odeint(self._rhs, y0, t_fine)
        solution = np.maximum(solution, 0.0)
        daily = solution[np.arange(0, self.days * n_sub + 1, n_sub)]
        self.time = np.arange(self.days + 1)
        self.S = daily[:, 0].copy()
        self.E = daily[:, 1].copy()
        self.I = daily[:, 2].copy()
        self.Sq = daily[:, 3].copy()
        self.Eq = daily[:, 4].copy()
        self.H = daily[:, 5].copy()
        self.R = daily[:, 6].copy()

    def as_dict(self):
        """Return the last solution as a dictionary of arrays."""
        if self.S is None:
            raise RuntimeError("call solve_ode() before as_dict()")
        return {"time": self.time, "S": self.S, "E": self.E, "I": self.I,
                "Sq": self.Sq, "Eq": self.Eq, "H": self.H, "R": self.R}
