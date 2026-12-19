"""Susceptible-Exposed-Infectious-Recovered (SEIR) model with daily explicit updates."""

import numpy as np

from .utils import check_initial_total, require_non_negative, require_positive, resolve_time_grid

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": None,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "exposed_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR model with mass-action transmission, advanced by explicit (Euler) daily updates.

    For each step of length h (h = dt, default one day):
        new = beta*S*(I + eps*E)/N
        S <- S - h*new
        E <- E + h*(new - sigma*E)
        I <- I + h*(sigma*E - gamma*I)
        R <- R + h*gamma*I
    eps (exposed_infectiousness) is 0 for the standard model.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.sigma = require_positive("sigma", cfg["sigma"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.E0 = require_non_negative("E0", cfg["E0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R0 = require_non_negative("R0", cfg["R0"])
        self.eps = require_non_negative("exposed_infectiousness", cfg["exposed_infectiousness"])
        if cfg["S0"] is None:
            self.S0 = self.N - self.E0 - self.I0 - self.R0
        else:
            self.S0 = require_non_negative("S0", cfg["S0"])
        check_initial_total(self.N, {"S0": self.S0, "E0": self.E0,
                                     "I0": self.I0, "R0": self.R0})
        self.days, self.steps_per_day = resolve_time_grid(cfg["days"], cfg["dt"])
        self.step_size = 1.0 / self.steps_per_day
        self.R0_basic = self.beta / self.gamma

    def run_simulation(self):
        """Return S, E, I, R and time arrays (one value per day) plus the basic reproduction number."""
        h = self.step_size
        n_days = self.days
        out = np.empty((n_days + 1, 4))
        S, E, I, R = float(self.S0), float(self.E0), float(self.I0), float(self.R0)
        out[0] = (S, E, I, R)
        for day in range(1, n_days + 1):
            for _ in range(self.steps_per_day):
                new = self.beta * S * (I + self.eps * E) / self.N
                dS = -new
                dE = new - self.sigma * E
                dI = self.sigma * E - self.gamma * I
                dR = self.gamma * I
                S = max(S + h * dS, 0.0)
                E = max(E + h * dE, 0.0)
                I = max(I + h * dI, 0.0)
                R = max(R + h * dR, 0.0)
            out[day] = (S, E, I, R)
        return {
            "S": out[:, 0].copy(),
            "E": out[:, 1].copy(),
            "I": out[:, 2].copy(),
            "R": out[:, 3].copy(),
            "time": np.arange(n_days + 1, dtype=float),
            "R0_basic": float(self.R0_basic),
        }
