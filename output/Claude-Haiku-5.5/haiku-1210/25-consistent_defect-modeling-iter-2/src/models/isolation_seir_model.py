"""Seven-state SEIR model with susceptible isolation, exposed isolation and hospital care.

Compartments:
    S   susceptible            Sq  susceptible in isolation
    E   exposed (incubating)   Eq  exposed in isolation
    I   infectious             H   hospitalised
    R   recovered

Flows (per day):
    S  -> E   beta * S * I / N       (infection)
    E  -> I   sigma * E              (onset of infectiousness)
    I  -> R   gamma * I              (recovery)
    S  -> Sq  q * S                  (susceptible isolation)
    Sq -> S   lambda_val * Sq        (release from susceptible isolation)
    E  -> Eq  alpha * E              (exposed isolation)
    Eq -> H   deltaH * Eq            (isolated exposed individuals hospitalised)
    I  -> H   deltaI * I             (hospitalisation)
    H  -> R   gammaI * H             (recovery in hospital)

A rate of 0 disables the corresponding flow.
"""

import logging

import numpy as np

from models.numerics import integrate_rk4
from models.validation import ParameterValidator, check_result_consistency

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 58500000,
    "beta": 0.35,
    "sigma": 0.2,
    "gamma": 0.05,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.01,
    "deltaH": 0.02,
    "alpha": 0.05,
    "E0": 200,
    "I0": 50,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

_RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
              "lambda_val", "deltaH", "alpha")
_INITIAL_KEYS = ("E0", "I0", "Sq0", "Eq0", "H0", "R0")


class IsolationSEIRModel:
    """SEIR model extended with isolation and hospitalisation states."""

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user)
        if "S0" not in user:
            cfg["S0"] = cfg["N"] - sum(cfg[key] for key in _INITIAL_KEYS)

        initial = {"S0": cfg["S0"]}
        initial.update({key: cfg[key] for key in _INITIAL_KEYS})
        ParameterValidator().check(
            cfg["N"],
            initial,
            {key: cfg[key] for key in _RATE_KEYS},
            cfg["days"],
            cfg["dt"],
        )

        self.N = cfg["N"]
        self.S0 = cfg["S0"]
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.q = float(cfg["q"])
        self.deltaI = float(cfg["deltaI"])
        self.gammaI = float(cfg["gammaI"])
        self.lambda_val = float(cfg["lambda_val"])
        self.deltaH = float(cfg["deltaH"])
        self.alpha = float(cfg["alpha"])
        self.E0 = cfg["E0"]
        self.I0 = cfg["I0"]
        self.Sq0 = cfg["Sq0"]
        self.Eq0 = cfg["Eq0"]
        self.H0 = cfg["H0"]
        self.R0 = cfg["R0"]
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])

        # Results filled by solve_ode().
        self.time = None
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def _derivatives(self, y):
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, r = y
        infection = self.beta * s * i / self.N
        s_to_sq = self.q * s
        sq_to_s = self.lambda_val * sq
        e_to_i = self.sigma * e
        e_to_eq = self.alpha * e
        eq_to_h = self.deltaH * eq
        i_to_r = self.gamma * i
        i_to_h = self.deltaI * i
        h_to_r = self.gammaI * h
        return np.array([
            -infection - s_to_sq + sq_to_s,          # S
            infection - e_to_i - e_to_eq,            # E
            e_to_i - i_to_r - i_to_h,                # I
            s_to_sq - sq_to_s,                       # Sq
            e_to_eq - eq_to_h,                       # Eq
            eq_to_h + i_to_h - h_to_r,               # H
            i_to_r + h_to_r,                         # R
        ])

    def solve_ode(self):
        """Integrate the system and store one value per day in the attributes."""
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        traj = integrate_rk4(self._derivatives, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
        issues = check_result_consistency(
            {"S": self.S, "E": self.E, "I": self.I, "Sq": self.Sq,
             "Eq": self.Eq, "H": self.H, "R": self.R},
            self.N,
        )
        for issue in issues:
            logger.warning("Isolation SEIR consistency check: %s", issue)
