"""Improved SEIR model with isolation (seven compartments).

Compartments: S (susceptible), E (exposed), I (infectious), Sq (isolated
susceptible), Eq (isolated exposed), H (hospitalised), R (removed).

Transitions and rates::

    S  -> E   beta * S * I / N          (infection)
    S  -> Sq  q * S                     (isolation of susceptibles)
    Sq -> S   lambda_val * Sq           (release from isolation)
    E  -> I   sigma * E                 (onset of infectiousness)
    E  -> Eq  alpha * E                 (isolation of exposed)
    Eq -> R   gamma * Eq                (isolated exposed clear the infection)
    I  -> H   deltaI * I                (hospitalisation)
    I  -> R   gammaI * I                (recovery)
    H  -> R   deltaH * H                (discharge)

A rate of zero disables the corresponding transition.
"""

import numpy as np

from models.ode_utils import (check_nonnegative, check_positive,
                              check_population_split, check_time_settings,
                              integrate_ode)

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")
RATE_NAMES = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
              "lambda_val", "deltaH", "alpha")
INITIAL_NAMES = ("E0", "I0", "Sq0", "Eq0", "H0", "R0")

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.4,
    "sigma": 0.2,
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
    "dt": 0.1,
}


class IsolationSEIRModel:
    """SEIR model extended with isolation and hospitalisation compartments."""

    def __init__(self, config=None):
        user_config = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user_config)

        self.N = check_positive("N", cfg["N"])
        for name in RATE_NAMES:
            setattr(self, name, check_nonnegative(name, cfg[name]))
        self.initial = {name: check_nonnegative(name, cfg[name])
                        for name in INITIAL_NAMES}
        default_s0 = self.N - sum(self.initial.values())
        self.S0 = check_nonnegative("S0", user_config.get("S0", default_s0))
        check_population_split(self.N, S=self.S0, **self.initial)
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])

        # Populated by solve_ode()
        self.time = None
        self.S = self.E = self.I = None
        self.Sq = self.Eq = self.H = self.R = None

    def _initial_state(self):
        return np.array([
            self.S0,
            self.initial["E0"],
            self.initial["I0"],
            self.initial["Sq0"],
            self.initial["Eq0"],
            self.initial["H0"],
            self.initial["R0"],
        ], dtype=float)

    def _rhs(self, t, y):
        """Right-hand side of the seven-compartment system."""
        S, E, I, Sq, Eq, H, R = y
        infection = self.beta * S * I / self.N
        s_to_sq = self.q * S
        sq_to_s = self.lambda_val * Sq
        e_to_i = self.sigma * E
        e_to_eq = self.alpha * E
        eq_to_r = self.gamma * Eq
        i_to_h = self.deltaI * I
        i_to_r = self.gammaI * I
        h_to_r = self.deltaH * H
        return np.array([
            -infection - s_to_sq + sq_to_s,
            infection - e_to_i - e_to_eq,
            e_to_i - i_to_h - i_to_r,
            s_to_sq - sq_to_s,
            e_to_eq - eq_to_r,
            i_to_h - h_to_r,
            i_to_r + eq_to_r + h_to_r,
        ])

    def solve_ode(self):
        """Integrate the system and set the attributes S, E, I, Sq, Eq, H, R, time.

        Returns the same data as a dict for convenience.
        """
        y = integrate_ode(self._rhs, self._initial_state(), self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = np.ascontiguousarray(y[:, 0])
        self.E = np.ascontiguousarray(y[:, 1])
        self.I = np.ascontiguousarray(y[:, 2])
        self.Sq = np.ascontiguousarray(y[:, 3])
        self.Eq = np.ascontiguousarray(y[:, 4])
        self.H = np.ascontiguousarray(y[:, 5])
        self.R = np.ascontiguousarray(y[:, 6])
        return self.results()

    def results(self):
        """Return the last solution as a dict of arrays (call solve_ode first)."""
        if self.time is None:
            raise RuntimeError("solve_ode() must be called before results()")
        out = {"time": self.time}
        for name in STATE_NAMES:
            out[name] = getattr(self, name)
        return out
