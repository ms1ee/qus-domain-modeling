"""Improved SEIR model with isolation mechanisms (seven states).

States: S (susceptible), E (exposed), I (infectious), Sq (susceptible in
isolation), Eq (exposed in isolation), H (hospital treatment), R (removed).

Transitions (rates per day):
    S  -> E   beta * S * I / N          (infection)
    S  -> Sq  q * S                     (susceptible isolation, rate q)
    Sq -> S   alpha * Sq                (release from isolation)
    E  -> I   sigma * E                 (onset of infectiousness)
    E  -> Eq  lambda_val * E            (exposed isolation)
    Eq -> H   deltaH * Eq               (hospitalisation of isolated exposed)
    I  -> H   deltaI * I                (hospitalisation of infectious)
    I  -> R   gamma * I                 (recovery)
    H  -> R   gammaI * H                (recovery in hospital)

A rate of 0 disables the corresponding transition.
"""

import numpy as np

from models._common import ConfigErrors, check_number, check_population, integrate_daily, steps_per_day
from models._common import check_days

DEFAULT_CONFIG = {
    "N": 58000000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.02,
    "alpha": 0.01,
    "S0": 57999900,
    "E0": 50,
    "I0": 50,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

RATE_NAMES = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
              "lambda_val", "deltaH", "alpha")
STATE_NAMES = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation and hospital treatment."""

    def __init__(self, config):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        errors = ConfigErrors()
        self.N = errors.run(lambda: check_number("N", cfg["N"], minimum=0, strict_min=True))
        for name in RATE_NAMES:
            setattr(self, name, errors.run(
                lambda n=name: check_number(n, cfg[n], minimum=0)))
        initial = {}
        for name in STATE_NAMES:
            initial[name] = errors.run(lambda n=name: check_number(n, cfg[n], minimum=0))
        self.days = errors.run(lambda: check_days(cfg["days"]))
        self.dt = cfg["dt"]
        self.steps_per_day = errors.run(lambda: steps_per_day(cfg["dt"]))
        if self.N is not None and None not in initial.values():
            errors.run(lambda: check_population(
                self.N, {"S0": initial["S0"], "E0": initial["E0"], "I0": initial["I0"],
                         "Sq0": initial["Sq0"], "Eq0": initial["Eq0"],
                         "H0": initial["H0"], "R0": initial["R0"]}))
        errors.raise_if_any("Invalid isolation SEIR model configuration")
        self._initial = [initial[name] for name in STATE_NAMES]
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def _derivative(self, y):
        """Right-hand side of the seven-state system (total population conserved)."""
        S, E, I, Sq, Eq, H, R = y
        infection = self.beta * S * I / self.N
        dS = -infection - self.q * S + self.alpha * Sq
        dE = infection - self.sigma * E - self.lambda_val * E
        dI = self.sigma * E - self.deltaI * I - self.gamma * I
        dSq = self.q * S - self.alpha * Sq
        dEq = self.lambda_val * E - self.deltaH * Eq
        dH = self.deltaI * I + self.deltaH * Eq - self.gammaI * H
        dR = self.gamma * I + self.gammaI * H
        return np.array([dS, dE, dI, dSq, dEq, dH, dR])

    def solve_ode(self):
        """Integrate the system; sets attributes S, E, I, Sq, Eq, H, R (one value per day).

        Returns a dictionary with the same arrays and the 'time' array.
        """
        traj = integrate_daily(self._derivative, self._initial, self.days, self.steps_per_day)
        (self.S, self.E, self.I, self.Sq,
         self.Eq, self.H, self.R) = (traj[:, k].copy() for k in range(7))
        self.time = np.arange(self.days + 1, dtype=float)
        return {
            "S": self.S, "E": self.E, "I": self.I, "Sq": self.Sq,
            "Eq": self.Eq, "H": self.H, "R": self.R, "time": self.time,
        }
