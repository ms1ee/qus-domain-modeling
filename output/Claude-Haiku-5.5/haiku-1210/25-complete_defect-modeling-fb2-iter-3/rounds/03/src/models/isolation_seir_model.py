"""Seven-state SEIR model with susceptible isolation (Sq), exposed isolation (Eq) and hospitalisation (H)."""

from __future__ import annotations

import logging

import numpy as np

from models.base import EpidemicModel, merge_config
from validation import (check_integer, check_non_negative, check_positive)

logger = logging.getLogger(__name__)


class IsolationSEIRModel(EpidemicModel):
    """SEIR model extended with isolation and hospital states.

    States (index): S(0) E(1) I(2) Sq(3) Eq(4) H(5) R(6).

    Transitions (rate expressions):
      0  S  -> E   beta * S * I / N     infection
      1  S  -> Sq  q * S * I            susceptible isolation
      2  Sq -> S   lambda_val * Sq      release of isolated susceptibles
      3  E  -> I   sigma * E            progression to infectious
      4  E  -> Eq  q * E * I            exposed isolation
      5  Eq -> E   alpha * Eq           release of isolated exposed
      6  I  -> H   deltaI * I           hospitalisation
      7  I  -> R   gamma * I            recovery of non-hospitalised cases
      8  H  -> R   gammaI * H           recovery in hospital
      9  Eq -> H   deltaH * Eq          isolated exposed cases that develop symptoms

    A rate parameter equal to 0 disables the corresponding transition.
    """

    DEFAULTS = {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "q": 0.000001,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.0, "deltaH": 0.02,
        "alpha": 0.0, "S0": 9990, "E0": 0, "I0": 10, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 1.0,
    }

    # (source index, destination index) for each transition in _rates order
    TRANSITIONS = ((0, 1), (0, 3), (3, 0), (1, 2), (1, 4), (4, 1), (2, 5), (2, 6), (5, 6), (4, 5))
    STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")

    def __init__(self, config=None) -> None:
        cfg = merge_config(self.DEFAULTS, config)
        population = check_integer("N", cfg["N"], minimum=1)
        self.beta = check_non_negative("beta", cfg["beta"])
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.q = check_non_negative("q", cfg["q"])
        self.deltaI = check_non_negative("deltaI", cfg["deltaI"])
        self.gammaI = check_non_negative("gammaI", cfg["gammaI"])
        self.lambda_val = check_non_negative("lambda_val", cfg["lambda_val"])
        self.deltaH = check_non_negative("deltaH", cfg["deltaH"])
        self.alpha = check_non_negative("alpha", cfg["alpha"])
        initial = [check_integer(name, cfg[name], minimum=0) for name in
                   ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")]
        if sum(initial) != population:
            raise ValueError("initial state counts must sum to N")
        days = check_integer("days", cfg["days"], minimum=1)
        super().__init__("IsolationSEIR", population, days, cfg["dt"])
        self.N = population
        self._initial = np.array(initial, dtype=float)
        coefficients = [self.beta, self.q, self.lambda_val, self.sigma, self.q,
                        self.alpha, self.deltaI, self.gamma, self.gammaI, self.deltaH]
        self.transition_count = int(sum(1 for c in coefficients if c > 0))
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None
        self.time = None
        self.solution = None

    def _rates(self, y: np.ndarray) -> np.ndarray:
        """Return the rate of every transition, in TRANSITIONS order."""
        s, e, i, sq, eq, h, _r = y
        n = self.N
        return np.array([
            self.beta * s * i / n,
            self.q * s * i,
            self.lambda_val * sq,
            self.sigma * e,
            self.q * e * i,
            self.alpha * eq,
            self.deltaI * i,
            self.gamma * i,
            self.gammaI * h,
            self.deltaH * eq,
        ])

    def _derivative(self, _t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side assembled from the transition rates."""
        rates = self._rates(y)
        dy = np.zeros(len(self.STATE_NAMES))
        for rate, (src, dst) in zip(rates, self.TRANSITIONS):
            dy[src] -= rate
            dy[dst] += rate
        return dy

    def solve_ode(self) -> None:
        """Integrate the seven-state model and set the attributes S, E, I, Sq, Eq, H, R."""
        self.solution = self.integrate(self._derivative, self._initial)
        self.time = self.time_axis()
        self.S, self.E, self.I, self.Sq, self.Eq, self.H, self.R = (
            self.solution[:, index].copy() for index in range(len(self.STATE_NAMES)))
