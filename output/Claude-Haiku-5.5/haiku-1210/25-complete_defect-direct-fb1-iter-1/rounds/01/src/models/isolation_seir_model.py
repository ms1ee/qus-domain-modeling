"""Improved SEIR model with isolation and hospital treatment.

Seven compartments: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised) and R. Transitions (rates per day):

    S  -> E   beta * S * I / N         (infection)
    S  -> Sq  q * S                    (isolation of susceptibles)
    Sq -> S   alpha * Sq               (release from isolation)
    E  -> I   sigma * E                (onset of infectiousness)
    E  -> Eq  lambda_val * E           (isolation of exposed individuals)
    Eq -> I   sigma * Eq               (onset among isolated exposed)
    Eq -> R   gamma * Eq               (clearance among isolated exposed)
    I  -> H   deltaI * I               (hospitalisation)
    I  -> R   gammaI * I               (recovery without hospitalisation)
    H  -> R   deltaH * H               (recovery from hospital)

A rate of zero disables the corresponding transition.
"""

from __future__ import annotations

import numpy as np

from models.integrators import integrate_euler
from validation import (
    check_compartments,
    check_days,
    check_dt,
    check_nonnegative,
    check_positive,
    merge_config,
)

DEFAULT_CONFIG = {
    "N": 10000000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.01,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.1,
    "alpha": 0.02,
    "E0": 10,
    "I0": 5,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation and hospitalisation."""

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

    def __init__(self, config: dict | None = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        explicit_s0 = config is not None and "S0" in config
        self.N = check_positive("N", cfg["N"])
        for key in self.RATE_KEYS:
            setattr(self, key, check_nonnegative(key, cfg[key]))
        self.E0 = check_nonnegative("E0", cfg["E0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.Sq0 = check_nonnegative("Sq0", cfg["Sq0"])
        self.Eq0 = check_nonnegative("Eq0", cfg["Eq0"])
        self.H0 = check_nonnegative("H0", cfg["H0"])
        self.R0 = check_nonnegative("R0", cfg["R0"])
        if explicit_s0:
            self.S0 = check_nonnegative("S0", config["S0"])
        else:
            self.S0 = self.N - (
                self.E0 + self.I0 + self.Sq0 + self.Eq0 + self.H0 + self.R0
            )
        self.days = check_days(cfg["days"])
        self.steps_per_day = check_dt(cfg["dt"])
        self.dt = float(cfg["dt"])
        check_compartments(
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
        self.config = dict(cfg, S0=self.S0)
        # Populated by solve_ode().
        self.time = None
        self.S = self.E = self.I = None
        self.Sq = self.Eq = self.H = self.R = None

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, r = y
        infection = self.beta * s * i / self.N
        isolate_s = self.q * s
        release_sq = self.alpha * sq
        e_to_i = self.sigma * e
        e_to_eq = self.lambda_val * e
        eq_to_i = self.sigma * eq
        eq_to_r = self.gamma * eq
        i_to_h = self.deltaI * i
        i_to_r = self.gammaI * i
        h_to_r = self.deltaH * h

        d_s = -infection - isolate_s + release_sq
        d_e = infection - e_to_i - e_to_eq
        d_i = e_to_i + eq_to_i - i_to_h - i_to_r
        d_sq = isolate_s - release_sq
        d_eq = e_to_eq - eq_to_i - eq_to_r
        d_h = i_to_h - h_to_r
        d_r = i_to_r + eq_to_r + h_to_r
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self) -> None:
        """Integrate the system and store one value per day in attributes.

        Sets ``time``, ``S``, ``E``, ``I``, ``Sq``, ``Eq``, ``H`` and ``R``.
        """
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        states = integrate_euler(self._rhs, y0, self.days, self.steps_per_day)
        self.time = np.arange(self.days + 1)
        self.S = states[:, 0]
        self.E = states[:, 1]
        self.I = states[:, 2]
        self.Sq = states[:, 3]
        self.Eq = states[:, 4]
        self.H = states[:, 5]
        self.R = states[:, 6]
