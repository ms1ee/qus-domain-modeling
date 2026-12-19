"""Seven-state SEIR model with isolation measures.

States: S (susceptible), E (exposed), I (infectious), Sq (susceptible in
isolation), Eq (exposed in isolation), H (hospitalised), R (recovered).

Transitions (rates are per day):
  S  -> E   beta * S * I / N         infection
  E  -> I   sigma * E                 end of incubation
  I  -> R   gammaI * I                recovery of infectious individuals
  I  -> H   deltaI * I                hospitalisation
  H  -> R   gamma * H                 recovery of hospitalised patients
  S  -> Sq  q * S * I                 susceptible isolation
  E  -> Eq  q * E * I                 exposed isolation
  Sq -> S   lambda_val * Sq           release from isolation (0 disables)
  Eq -> R   alpha * Eq                clearance of isolated exposed (0 disables)
  Eq -> H   deltaH * Eq               isolated exposed who develop symptoms (0 disables)
"""

import logging

import numpy as np

from models._common import integrate_rk4, time_axis
from validation import (
    check_nonnegative,
    check_population_sum,
    check_positive,
    check_positive_int,
)

logger = logging.getLogger(__name__)

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.1,
    "gamma": 0.05,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.01,
    "deltaH": 0.1,
    "alpha": 0.2,
    "S0": None,  # None -> N minus all other compartments
    "E0": 0.0,
    "I0": 10.0,
    "Sq0": 0.0,
    "Eq0": 0.0,
    "H0": 0.0,
    "R0": 0.0,
    "days": 70,
    "dt": 0.1,
}


class IsolationSEIRModel:
    """Seven-state SEIR model with susceptible, exposed and hospital states."""

    def __init__(self, config=None):
        """Create the model; missing keys are taken from DEFAULT_CONFIG.

        Raises:
            ValueError: for negative rates/counts or inconsistent populations.
        """
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.sigma = check_nonnegative("sigma", cfg["sigma"])
        self.gamma = check_nonnegative("gamma", cfg["gamma"])
        self.q = check_nonnegative("q", cfg["q"])
        self.deltaI = check_nonnegative("deltaI", cfg["deltaI"])
        self.gammaI = check_nonnegative("gammaI", cfg["gammaI"])
        self.lambda_val = check_nonnegative("lambda_val", cfg["lambda_val"])
        self.deltaH = check_nonnegative("deltaH", cfg["deltaH"])
        self.alpha = check_nonnegative("alpha", cfg["alpha"])

        initial = {
            "E": check_nonnegative("E0", cfg["E0"]),
            "I": check_nonnegative("I0", cfg["I0"]),
            "Sq": check_nonnegative("Sq0", cfg["Sq0"]),
            "Eq": check_nonnegative("Eq0", cfg["Eq0"]),
            "H": check_nonnegative("H0", cfg["H0"]),
            "R": check_nonnegative("R0", cfg["R0"]),
        }
        if cfg["S0"] is None:
            cfg["S0"] = self.N - sum(initial.values())
        initial_s = check_nonnegative("S0", cfg["S0"])
        check_population_sum(self.N, {"S": initial_s, **initial})
        self.initial_state = np.array(
            [initial_s] + [initial[name] for name in STATE_NAMES[1:]], dtype=float
        )
        self.days = check_positive_int("days", cfg["days"])
        self.dt = check_positive("dt", cfg["dt"])

        self.time = None
        self.solution = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def _derivative(self, state):
        """Return the time derivatives of the seven states."""
        s, e, i, sq, eq, h, _ = state
        infection = self.beta * s * i / self.N
        iso_s = self.q * s * i
        iso_e = self.q * e * i
        release_s = self.lambda_val * sq
        clear_eq = self.alpha * eq
        hosp_eq = self.deltaH * eq
        return np.array(
            [
                -infection - iso_s + release_s,                    # S
                infection - self.sigma * e - iso_e,                # E
                self.sigma * e - (self.gammaI + self.deltaI) * i,  # I
                iso_s - release_s,                                 # Sq
                iso_e - clear_eq - hosp_eq,                        # Eq
                self.deltaI * i + hosp_eq - self.gamma * h,        # H
                self.gammaI * i + self.gamma * h + clear_eq,       # R
            ]
        )

    def solve_ode(self):
        """Integrate the model and set the attributes S, E, I, Sq, Eq, H, R.

        Also sets ``time`` (day indices) and ``solution`` (full trajectory).
        """
        trajectory = integrate_rk4(
            self._derivative, self.initial_state, self.days, self.dt
        )
        self.time = time_axis(self.days)
        self.solution = trajectory
        self.S = trajectory[:, 0].copy()
        self.E = trajectory[:, 1].copy()
        self.I = trajectory[:, 2].copy()
        self.Sq = trajectory[:, 3].copy()
        self.Eq = trajectory[:, 4].copy()
        self.H = trajectory[:, 5].copy()
        self.R = trajectory[:, 6].copy()

    def as_dict(self):
        """Return the trajectory as a dict of numpy arrays (solves if needed)."""
        if self.solution is None:
            self.solve_ode()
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
