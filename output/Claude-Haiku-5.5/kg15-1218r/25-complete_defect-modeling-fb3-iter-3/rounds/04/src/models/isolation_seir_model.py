"""Seven-state SEIR model with isolation and hospital treatment.

States (index in the state vector):
    0 S   susceptible
    1 E   exposed (latent)
    2 I   infectious
    3 Sq  susceptible in isolation
    4 Eq  exposed in isolation
    5 H   hospitalised
    6 R   recovered

Transitions (flux per day):
    S  -> E   beta * S * I / N            infection
    E  -> I   sigma * E                   progression
    I  -> R   gamma * I                   recovery
    S  -> Sq  q * S * I                   isolation of susceptibles
    E  -> Eq  q * E * I                   isolation of exposed
    I  -> H   deltaI * I                  hospitalisation
    H  -> R   gammaI * H                  recovery of hospitalised
    Sq -> S   lambda_val * Sq             release from isolation
    Eq -> E   alpha * Eq                  release of isolated exposed
    Eq -> R   deltaH * Eq                 clearance of isolated exposed
A rate of 0 disables the corresponding transition.
"""

from __future__ import annotations

import numpy as np

from models.base import (
    EpidemicModel,
    check_closed_population,
    check_non_negative,
    check_positive,
    merge_config,
    rk4_integrate,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.01,
    "deltaH": 0.02,
    "alpha": 0.05,
    "S0": None,          # None -> N minus all other initial compartments
    "E0": 0,
    "I0": 1,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
             "lambda_val", "deltaH", "alpha")
STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")


class IsolationSEIRModel(EpidemicModel):
    """Seven-state SEIR model with isolation of susceptible and exposed people.

    After calling ``solve_ode()`` the attributes ``S, E, I, Sq, Eq, H, R``
    hold numpy arrays with one value per day, and ``time`` holds the day index.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        super().__init__("IsolationSEIR", cfg["N"], cfg["days"], cfg["dt"])
        for key in RATE_KEYS:
            setattr(self, key, check_non_negative(key, cfg[key]))
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.E0 = check_non_negative("E0", cfg["E0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.Sq0 = check_non_negative("Sq0", cfg["Sq0"])
        self.Eq0 = check_non_negative("Eq0", cfg["Eq0"])
        self.H0 = check_non_negative("H0", cfg["H0"])
        self.R0 = check_non_negative("R0", cfg["R0"])
        if cfg["S0"] is None:
            self.S0 = float(self.N) - (self.E0 + self.I0 + self.Sq0
                                       + self.Eq0 + self.H0 + self.R0)
        else:
            self.S0 = check_non_negative("S0", cfg["S0"])
        check_closed_population(
            self.S0 + self.E0 + self.I0 + self.Sq0 + self.Eq0 + self.H0 + self.R0,
            self.N, "IsolationSEIR model",
        )
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None
        self.time = None

    def _initial_vector(self) -> list:
        return [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]

    def flows(self, y: np.ndarray) -> tuple:
        """Return the transitions as (source index, target index, flux) tuples."""
        S, E, I, Sq, Eq, H, _R = y
        N = self.N
        return (
            (0, 1, self.beta * S * I / N),
            (1, 2, self.sigma * E),
            (2, 6, self.gamma * I),
            (0, 3, self.q * S * I),
            (1, 4, self.q * E * I),
            (2, 5, self.deltaI * I),
            (5, 6, self.gammaI * H),
            (3, 0, self.lambda_val * Sq),
            (4, 1, self.alpha * Eq),
            (4, 6, self.deltaH * Eq),
        )

    def derivatives(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-state system."""
        dy = np.zeros(len(STATE_NAMES))
        for source, target, flux in self.flows(y):
            dy[source] -= flux
            dy[target] += flux
        return dy

    def solve_ode(self) -> None:
        """Integrate the system and store the daily trajectories as attributes."""
        trajectory = rk4_integrate(self.derivatives, self._initial_vector(),
                                   self.days, self.steps_per_day)
        self.S = trajectory[:, 0].copy()
        self.E = trajectory[:, 1].copy()
        self.I = trajectory[:, 2].copy()
        self.Sq = trajectory[:, 3].copy()
        self.Eq = trajectory[:, 4].copy()
        self.H = trajectory[:, 5].copy()
        self.R = trajectory[:, 6].copy()
        self.time = np.arange(self.days + 1, dtype=float)
