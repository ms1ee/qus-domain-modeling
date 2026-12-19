"""Improved SEIR model with isolation measures (seven compartments).

Compartments: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised), R (recovered).

Transitions:
    S  -> E   beta*S*I/N          infection
    S  -> Sq  q*S                 isolation of susceptibles
    Sq -> S   lambda_val*Sq       release of isolated susceptibles
    E  -> I   sigma*E             onset of infectiousness
    E  -> Eq  q*E                 isolation of exposed individuals
    Eq -> E   alpha*Eq            release of isolated exposed individuals
    Eq -> H   deltaH*Eq           isolated exposed developing severe disease
    I  -> H   deltaI*I            hospitalisation
    I  -> R   gamma*I             natural recovery
    H  -> R   gammaI*H            recovery in hospital
A rate of 0 disables the corresponding transition.
"""

import numpy as np

from config import ISOLATION_DEFAULTS
from models.base import EpidemicModel
from parameter_validator import validate_or_raise
from utils import check_population_conservation, default_remainder, get_logger

logger = get_logger()


class IsolationSEIRModel(EpidemicModel):
    """Seven-state SEIR model with isolation and hospitalisation."""

    STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")

    def __init__(self, config=None):
        given = dict(config or {})
        cfg = {**ISOLATION_DEFAULTS, **given}
        if "S0" not in given:
            others = {k: cfg[k] for k in ("E0", "I0", "Sq0", "Eq0", "H0", "R0")}
            cfg["S0"] = default_remainder(cfg["N"], others, cfg["S0"])
        validate_or_raise("ISOLATION", cfg)
        super().__init__("IsolationSEIR", cfg["N"], cfg["days"], cfg["dt"])

        self.transmission_rate = float(cfg["beta"])
        self.incubation_rate = float(cfg["sigma"])
        self.recovery_rate = float(cfg["gamma"])
        self.isolation_rate = float(cfg["q"])
        self.hospitalization_rate = float(cfg["deltaI"])
        self.infectious_recovery_rate = float(cfg["gammaI"])
        self.lambda_val = float(cfg["lambda_val"])
        self.delta_h = float(cfg["deltaH"])
        self.alpha = float(cfg["alpha"])
        self.initial_state = np.array(
            [
                float(cfg["S0"]),
                float(cfg["E0"]),
                float(cfg["I0"]),
                float(cfg["Sq0"]),
                float(cfg["Eq0"]),
                float(cfg["H0"]),
                float(cfg["R0"]),
            ],
            dtype=float,
        )
        # Results are filled by solve_ode().
        self.time = None
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def solve_ode(self):
        """Integrate the seven-state system and set the state attributes.

        After the call, S, E, I, Sq, Eq, H, R and time are numpy arrays with
        one value per day (day 0..days).
        """
        beta = self.transmission_rate
        sigma = self.incubation_rate
        gamma = self.recovery_rate
        q = self.isolation_rate
        delta_i = self.hospitalization_rate
        gamma_i = self.infectious_recovery_rate
        lam = self.lambda_val
        delta_h = self.delta_h
        alpha = self.alpha
        population = float(self.N)

        def rhs(y):
            s, e, i, sq, eq, h, _ = y
            infection = beta * s * i / population
            return np.array(
                [
                    -infection - q * s + lam * sq,                 # S
                    infection - sigma * e - q * e + alpha * eq,    # E
                    sigma * e - delta_i * i - gamma * i,           # I
                    q * s - lam * sq,                              # Sq
                    q * e - alpha * eq - delta_h * eq,             # Eq
                    delta_i * i + delta_h * eq - gamma_i * h,      # H
                    gamma * i + gamma_i * h,                       # R
                ]
            )

        out = self._integrate(rhs, self.initial_state)
        check_population_conservation(out.sum(axis=1), self.N, logger=logger)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = out[:, 0].copy()
        self.E = out[:, 1].copy()
        self.I = out[:, 2].copy()
        self.Sq = out[:, 3].copy()
        self.Eq = out[:, 4].copy()
        self.H = out[:, 5].copy()
        self.R = out[:, 6].copy()
