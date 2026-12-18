"""Seven-state SEIR model with isolation measures.

States: S (susceptible), E (exposed), I (infectious), Sq (susceptible in isolation),
Eq (exposed in isolation), H (hospitalised), R (recovered).

Transitions and rates:
    S  -> E   beta * S * I / N      infection
    S  -> Sq  q * S                 isolation of susceptibles
    Sq -> S   alpha * Sq            release from isolation
    E  -> I   sigma * E             progression to infectious
    E  -> Eq  lambda_val * E        isolation of exposed individuals
    Eq -> H   deltaH * Eq           hospitalisation of isolated exposed individuals
    I  -> H   deltaI * I            hospitalisation of infectious individuals
    I  -> R   gamma * I             recovery at home
    H  -> R   gammaI * H            recovery in hospital

A rate of 0 disables the corresponding transition.
"""
from __future__ import annotations

import logging

import numpy as np

from models._common import (
    check_initial_conditions,
    check_non_negative,
    check_population,
    check_time_parameters,
    clip_nonnegative,
    merge_config,
    raise_if_errors,
    rk4_integrate,
)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.4,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.1,
    "alpha": 0.01,
    "E0": 10,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}
OTHER_COMPARTMENTS = ("E0", "I0", "Sq0", "Eq0", "H0", "R0")
RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")
STATE_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


class IsolationSEIRModel:
    """Seven-state SEIR model with susceptible and exposed isolation.

    After construction the state arrays S, E, I, Sq, Eq, H, R are None until
    ``solve_ode()`` is called.
    """

    def __init__(self, config=None):
        self.config = self.validate_config(config)
        cfg = self.config
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.q = float(cfg["q"])
        self.deltaI = float(cfg["deltaI"])
        self.gammaI = float(cfg["gammaI"])
        self.lambda_val = float(cfg["lambda_val"])
        self.deltaH = float(cfg["deltaH"])
        self.alpha = float(cfg["alpha"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.initial_state = np.array(
            [cfg["S0"], cfg["E0"], cfg["I0"], cfg["Sq0"], cfg["Eq0"], cfg["H0"], cfg["R0"]],
            dtype=float,
        )
        self.time = None
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    @staticmethod
    def validate_config(config) -> dict:
        """Validate a configuration and return the merged parameter dictionary."""
        cfg = merge_config(DEFAULT_CONFIG, config, OTHER_COMPARTMENTS)
        errors: list = []
        check_population(cfg["N"], errors)
        check_non_negative({k: cfg[k] for k in RATE_KEYS}, errors)
        check_time_parameters(cfg["days"], cfg["dt"], errors)
        check_initial_conditions(cfg["N"], {k: cfg[k] for k in STATE_KEYS}, errors)
        raise_if_errors(errors)
        return cfg

    def _derivatives(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-state system."""
        S, E, I, Sq, Eq, H, _ = y
        N = float(self.N)
        t_infection = self.beta * S * I / N
        t_isolate_s = self.q * S
        t_release = self.alpha * Sq
        t_progress = self.sigma * E
        t_isolate_e = self.lambda_val * E
        t_hosp_exposed = self.deltaH * Eq
        t_hosp = self.deltaI * I
        t_recover_home = self.gamma * I
        t_recover_hosp = self.gammaI * H

        dS = -t_infection - t_isolate_s + t_release
        dE = t_infection - t_progress - t_isolate_e
        dI = t_progress - t_hosp - t_recover_home
        dSq = t_isolate_s - t_release
        dEq = t_isolate_e - t_hosp_exposed
        dH = t_hosp + t_hosp_exposed - t_recover_hosp
        dR = t_recover_home + t_recover_hosp
        return np.array([dS, dE, dI, dSq, dEq, dH, dR])

    def solve_ode(self) -> None:
        """Integrate the system and set the attributes S, E, I, Sq, Eq, H, R and time."""
        self.validate_config(self.config)
        traj = rk4_integrate(
            self._derivatives,
            self.initial_state,
            self.days,
            self.dt,
            project=clip_nonnegative,
        )
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
