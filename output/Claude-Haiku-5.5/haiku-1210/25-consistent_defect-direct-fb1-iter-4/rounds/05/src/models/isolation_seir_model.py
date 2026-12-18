"""Seven-compartment SEIR model with isolation (quarantine) and hospital treatment.

Compartments: S, E, I, Sq (isolated susceptibles), Eq (isolated exposed),
H (hospitalised), R (removed).

Flows::

    S  -> E   beta * S * I / N      infection
    S  -> Sq  q * S                 susceptible isolation
    Sq -> S   alpha * Sq            release from susceptible isolation
    E  -> I   sigma * E             onset of infectiousness
    E  -> Eq  lambda_val * E        exposed isolation
    Eq -> H   deltaH * Eq           isolated exposed admitted to hospital
    I  -> H   deltaI * I            hospitalisation of infectious individuals
    I  -> R   gamma * I             recovery
    H  -> R   gammaI * H            recovery in hospital

A rate of 0 disables the corresponding flow.
"""

import numpy as np

from .numerics import rk4_integrate
from .validation import (
    as_config_dict,
    default_susceptible,
    require_initial_conditions,
    require_population,
    require_rate,
    require_time,
)

DEFAULT_CONFIG = {
    "N": 58500000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.02,
    "alpha": 0.01,
    "E0": 0,
    "I0": 100,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")
INITIAL_KEYS = ("E0", "I0", "Sq0", "Eq0", "H0", "R0")


class IsolationSEIRModel:
    """SEIR model with isolation of susceptible and exposed people and hospital care.

    After calling :meth:`solve_ode`, the attributes ``S, E, I, Sq, Eq, H, R``
    hold numpy arrays with one value per day, and ``time`` holds the day index.
    """

    def __init__(self, config=None):
        user_cfg = as_config_dict(config)
        cfg = {**DEFAULT_CONFIG, **user_cfg}
        if "S0" not in user_cfg:
            cfg["S0"] = default_susceptible(
                cfg["N"], cfg["E0"], cfg["I0"], cfg["Sq0"], cfg["Eq0"], cfg["H0"], cfg["R0"]
            )
        self.config = cfg
        self.N = require_population(cfg["N"])
        for key in RATE_KEYS:
            setattr(self, key, require_rate(key, cfg[key]))
        s0 = require_rate("S0", cfg["S0"], upper=float("inf"))
        values = {key: require_rate(key, cfg[key], upper=float("inf")) for key in INITIAL_KEYS}
        require_initial_conditions(
            self.N,
            S0=s0,
            E0=values["E0"],
            I0=values["I0"],
            Sq0=values["Sq0"],
            Eq0=values["Eq0"],
            H0=values["H0"],
            R0=values["R0"],
        )
        self.initial_state = np.array(
            [s0, values["E0"], values["I0"], values["Sq0"], values["Eq0"], values["H0"], values["R0"]],
            dtype=float,
        )
        self.days, self.dt = require_time(cfg["days"], cfg["dt"])
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def _derivative(self, y):
        """Right-hand side of the seven-compartment system."""
        S, E, I, Sq, Eq, H, R = y
        infection = self.beta * S * I / self.N
        q_out = self.q * S
        release = self.alpha * Sq
        onset = self.sigma * E
        exposed_iso = self.lambda_val * E
        iso_to_hosp = self.deltaH * Eq
        inf_to_hosp = self.deltaI * I
        recovery = self.gamma * I
        hosp_recovery = self.gammaI * H
        return np.array([
            -infection - q_out + release,
            infection - onset - exposed_iso,
            onset - inf_to_hosp - recovery,
            q_out - release,
            exposed_iso - iso_to_hosp,
            inf_to_hosp + iso_to_hosp - hosp_recovery,
            recovery + hosp_recovery,
        ])

    def solve_ode(self):
        """Integrate the system and set the compartment arrays as attributes."""
        traj = rk4_integrate(self._derivative, self.initial_state, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
