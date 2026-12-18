"""Improved SEIR model with isolation compartments and hospital treatment.

Compartments: S, E, I, Sq (susceptible in isolation), Eq (exposed in isolation),
H (hospitalised), R (removed).

Transitions (rates are per day; a rate of 0 disables a transition):
    T1  S  -> E   : beta * S * I / N                 (infection)
    T2  S  -> Sq  : q * S                            (susceptible isolation, q used as given)
    T3  Sq -> S   : lambda_val * Sq                  (release from isolation)
    T4  E  -> I   : sigma * E                        (onset of infectiousness)
    T5  E  -> Eq  : alpha * E                        (exposed isolation)
    T6  Eq -> H   : sigma * Eq                       (isolated exposed move to hospital care)
    T7  Eq -> R   : gamma * Eq                       (isolated exposed removed)
    T8  I  -> H   : deltaI * I                       (hospitalisation)
    T9  I  -> R   : gammaI * I                       (recovery without hospital)
    T10 H  -> R   : deltaH * H                       (discharge)
Isolated (Sq, Eq) and hospitalised (H) individuals do not transmit the infection.
"""

from __future__ import annotations

import numpy as np
from scipy.integrate import odeint

from models._integrators import steps_per_day
from models._validation import (
    check_initial_conditions,
    check_number,
    check_time_parameters,
    raise_if_errors,
)

RATE_NAMES = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
              "lambda_val", "deltaH", "alpha")
INITIAL_NAMES = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.4,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.02,
    "deltaH": 0.02,
    "alpha": 0.05,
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


def validate_isolation_config(cfg: dict) -> list:
    """Return parameter problems for the isolation SEIR model."""
    errors: list = []
    n_ok = check_number("Population N", cfg["N"], errors, positive=True)
    for name in RATE_NAMES:
        check_number(name, cfg[name], errors, nonnegative=True)
    initial_ok = True
    initial = {}
    for name in INITIAL_NAMES:
        if not check_number(f"initial {name}", cfg[name], errors, nonnegative=True):
            initial_ok = False
        initial[name] = cfg[name]
    if n_ok and initial_ok:
        check_initial_conditions(initial, cfg["N"], errors)
    check_time_parameters(cfg["days"], cfg["dt"], errors)
    return errors


class IsolationSEIRModel:
    """Seven-compartment SEIR model with isolation and hospital treatment."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        raise_if_errors(validate_isolation_config(cfg), "isolation SEIR")
        self.config = cfg
        self.N = float(cfg["N"])
        for name in RATE_NAMES:
            setattr(self, name, float(cfg[name]))
        self.S0 = float(cfg["S0"])
        self.E0 = float(cfg["E0"])
        self.I0 = float(cfg["I0"])
        self.Sq0 = float(cfg["Sq0"])
        self.Eq0 = float(cfg["Eq0"])
        self.H0 = float(cfg["H0"])
        self.R0 = float(cfg["R0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        # Results, populated by solve_ode()
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def _rhs(self, y, t):
        """Right-hand side of the seven-compartment system."""
        s, e, i, sq, eq, h, _ = y
        n_pop = self.N
        infection = self.beta * s * i / n_pop          # T1
        s_to_sq = self.q * s                           # T2
        sq_to_s = self.lambda_val * sq                 # T3
        e_to_i = self.sigma * e                        # T4
        e_to_eq = self.alpha * e                       # T5
        eq_to_h = self.sigma * eq                      # T6
        eq_to_r = self.gamma * eq                      # T7
        i_to_h = self.deltaI * i                       # T8
        i_to_r = self.gammaI * i                       # T9
        h_to_r = self.deltaH * h                       # T10
        d_s = -infection - s_to_sq + sq_to_s
        d_e = infection - e_to_i - e_to_eq
        d_i = e_to_i - i_to_h - i_to_r
        d_sq = s_to_sq - sq_to_s
        d_eq = e_to_eq - eq_to_h - eq_to_r
        d_h = i_to_h + eq_to_h - h_to_r
        d_r = i_to_r + h_to_r + eq_to_r
        return [d_s, d_e, d_i, d_sq, d_eq, d_h, d_r]

    def solve_ode(self) -> dict:
        """Integrate the system with scipy.odeint.

        Sets the attributes S, E, I, Sq, Eq, H, R and time (one value per day)
        and returns them in a dictionary.
        """
        raise_if_errors(validate_isolation_config(self.config), "isolation SEIR")
        n_sub = steps_per_day(self.dt)
        t_fine = np.linspace(0.0, float(self.days), self.days * n_sub + 1)
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        sol = odeint(self._rhs, y0, t_fine, rtol=1e-8, atol=1e-8)
        if not np.all(np.isfinite(sol)):
            raise RuntimeError("Isolation SEIR integration produced non-finite values")
        sol = np.maximum(sol, 0.0)
        daily = sol[::n_sub]
        self.time = np.arange(self.days + 1)
        self.S, self.E, self.I = daily[:, 0], daily[:, 1], daily[:, 2]
        self.Sq, self.Eq, self.H, self.R = daily[:, 3], daily[:, 4], daily[:, 5], daily[:, 6]
        return self.to_dict()

    def to_dict(self) -> dict:
        """Return the last solution as a dictionary of arrays."""
        if self.S is None:
            raise RuntimeError("solve_ode() must be called before reading results")
        return {
            "time": self.time, "S": self.S, "E": self.E, "I": self.I,
            "Sq": self.Sq, "Eq": self.Eq, "H": self.H, "R": self.R,
        }
