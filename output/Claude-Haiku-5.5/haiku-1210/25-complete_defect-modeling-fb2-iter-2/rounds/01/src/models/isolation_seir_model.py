"""Seven-state SEIR model with isolation and hospital treatment (PRD 2.3).

States: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised) and R (removed).

Transitions and rates:
    S  -> E   : beta * S * I / N           (force of infection)
    S  -> Sq  : q * S                      (isolation of susceptibles)
    Sq -> S   : alpha * Sq                 (release from isolation)
    E  -> I   : sigma * E                  (incubation ends)
    E  -> Eq  : lambda_val * E             (isolation of exposed)
    Eq -> R   : gamma * Eq                 (isolated exposed clear the virus)
    I  -> H   : deltaI * I                 (hospitalisation)
    I  -> R   : gammaI * I                 (recovery without hospitalisation)
    H  -> R   : deltaH * H                 (discharge from hospital)

A rate of 0 disables the corresponding transition.
"""

from __future__ import annotations

from typing import Optional

import numpy as np

from models._common import (
    check_int,
    check_number,
    check_population_split,
    check_time_settings,
    integrate_ode,
    merge_config,
)

DEFAULT_CONFIG = {
    "N": 58_500_000,
    "beta": 0.25,
    "sigma": 0.2,
    "gamma": 0.05,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.1,
    "deltaH": 0.02,
    "alpha": 0.05,
    "S0": 58_500_000 - 300,
    "E0": 200,
    "I0": 100,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

RATE_KEYS = (
    "beta",
    "sigma",
    "gamma",
    "q",
    "deltaI",
    "gammaI",
    "lambda_val",
    "deltaH",
    "alpha",
)


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation of susceptible and exposed people.

    After ``solve_ode()`` the attributes S, E, I, Sq, Eq, H, R and time hold
    numpy arrays with one value per day.
    """

    def __init__(self, config: Optional[dict] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_int("N", cfg["N"], 1)
        self.beta = check_number("beta", cfg["beta"], non_negative=True)
        self.sigma = check_number("sigma", cfg["sigma"], non_negative=True)
        self.gamma = check_number("gamma", cfg["gamma"], non_negative=True)
        self.q = check_number("q", cfg["q"], non_negative=True)
        self.deltaI = check_number("deltaI", cfg["deltaI"], non_negative=True)
        self.gammaI = check_number("gammaI", cfg["gammaI"], non_negative=True)
        self.lambda_val = check_number("lambda_val", cfg["lambda_val"], non_negative=True)
        self.deltaH = check_number("deltaH", cfg["deltaH"], non_negative=True)
        self.alpha = check_number("alpha", cfg["alpha"], non_negative=True)
        self.S0 = check_int("S0", cfg["S0"], 0)
        self.E0 = check_int("E0", cfg["E0"], 0)
        self.I0 = check_int("I0", cfg["I0"], 0)
        self.Sq0 = check_int("Sq0", cfg["Sq0"], 0)
        self.Eq0 = check_int("Eq0", cfg["Eq0"], 0)
        self.H0 = check_int("H0", cfg["H0"], 0)
        self.R0 = check_int("R0", cfg["R0"], 0)
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])
        check_population_split(
            self.N,
            {
                "S0": self.S0,
                "E0": self.E0,
                "I0": self.I0,
                "Sq0": self.Sq0,
                "Eq0": self.Eq0,
                "H0": self.H0,
                "R0": self.R0,
            },
        )
        self.S = self.E = self.I = None
        self.Sq = self.Eq = self.H = self.R = None
        self.time = None
        self.max_mass_error = 0.0

    def _rhs(self, t: float, y) -> list:
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, r = y
        force = self.beta * s * i / self.N
        s_to_sq = self.q * s
        sq_to_s = self.alpha * sq
        e_to_i = self.sigma * e
        e_to_eq = self.lambda_val * e
        eq_to_r = self.gamma * eq
        i_to_h = self.deltaI * i
        i_to_r = self.gammaI * i
        h_to_r = self.deltaH * h
        return [
            -force - s_to_sq + sq_to_s,
            force - e_to_i - e_to_eq,
            e_to_i - i_to_h - i_to_r,
            s_to_sq - sq_to_s,
            e_to_eq - eq_to_r,
            i_to_h - h_to_r,
            i_to_r + h_to_r + eq_to_r,
        ]

    def solve_ode(self) -> None:
        """Integrate the system and store the daily state in attributes.

        Sets the attributes S, E, I, Sq, Eq, H, R and time (numpy arrays).
        """
        initial = [
            self.S0,
            self.E0,
            self.I0,
            self.Sq0,
            self.Eq0,
            self.H0,
            self.R0,
        ]
        state = integrate_ode(self._rhs, initial, self.days, self.dt)
        (
            self.S,
            self.E,
            self.I,
            self.Sq,
            self.Eq,
            self.H,
            self.R,
        ) = (state[:, k].copy() for k in range(7))
        self.time = np.arange(self.days + 1, dtype=float)
        self.max_mass_error = float(np.max(np.abs(state.sum(axis=1) - self.N)))

    def cumulative_infected(self) -> np.ndarray:
        """Return the cumulative number of people ever infected per day."""
        return self.E + self.Eq + self.I + self.H + self.R
