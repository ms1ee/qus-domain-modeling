"""Improved SEIR model with isolation and hospital treatment.

Seven compartments are tracked:

    S   susceptible                 Sq  susceptible in isolation
    E   exposed (latent)            Eq  exposed in isolation
    I   infectious                  H   hospitalised
    R   removed (recovered)

Transitions (rates are per day)::

    S  -> E   beta * S * I / N     (infection)           beta
    S  -> Sq  q * S                (isolation of susceptibles)  q
    Sq -> S   alpha * Sq           (release from isolation)     alpha
    E  -> I   sigma * E            (symptom onset)              sigma
    E  -> Eq  lambda_val * E       (exposed isolation)          lambda_val
    Eq -> R   deltaH * Eq          (clearance of isolated exposed) deltaH
    I  -> H   deltaI * I           (hospitalisation)            deltaI
    I  -> R   gamma * I            (natural recovery)           gamma
    H  -> R   gammaI * H           (recovery in hospital)       gammaI

A rate of 0 disables the corresponding transition.
"""

import numpy as np

from models.ode_utils import (
    check_positive,
    integrate_daily,
    merge_config,
    steps_per_day,
    to_days,
)

DEFAULT_CONFIG = {
    "N": 10000000,
    "beta": 0.4,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.02,
    "alpha": 0.05,
    "S0": None,
    "E0": 0.0,
    "I0": 10.0,
    "Sq0": 0.0,
    "Eq0": 0.0,
    "H0": 0.0,
    "R0": 0.0,
    "days": 70,
    "dt": 1.0,
}

_RATE_KEYS = (
    "beta", "sigma", "gamma", "q", "deltaI", "gammaI",
    "lambda_val", "deltaH", "alpha",
)
_STATE_KEYS = ("E0", "I0", "Sq0", "Eq0", "H0", "R0")


class IsolationSEIRModel:
    """Seven-compartment SEIR model with isolation and hospitalisation."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = float(cfg["N"])
        for key in _RATE_KEYS + _STATE_KEYS:
            setattr(self, key, float(cfg[key]))
        self.days = to_days(cfg["days"])
        self.dt = cfg["dt"]

        if cfg["S0"] is None:
            self.S0 = self.N - sum(getattr(self, k) for k in _STATE_KEYS)
        else:
            self.S0 = float(cfg["S0"])

        self._validate()

        # Result arrays, populated by solve_ode().
        self.time = None
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def _validate(self):
        """Check parameter validity and raise ValueError on problems."""
        check_positive("N", self.N)
        for key in _RATE_KEYS:
            check_positive(key, getattr(self, key), allow_zero=True)
        check_positive("S0", self.S0, allow_zero=True)
        for key in _STATE_KEYS:
            check_positive(key, getattr(self, key), allow_zero=True)
        total = self.S0 + sum(getattr(self, k) for k in _STATE_KEYS)
        if not np.isclose(total, self.N, rtol=1e-9, atol=1e-6):
            raise ValueError(
                f"initial compartments must sum to N (got {total} and N={self.N})"
            )
        steps_per_day(self.dt)

    def _rhs(self, y):
        """Right-hand side of the seven-compartment system."""
        s, e, i, sq, eq, h, _ = y
        infection = self.beta * s * i / self.N
        quarantine_s = self.q * s
        release_sq = self.alpha * sq
        onset = self.sigma * e
        quarantine_e = self.lambda_val * e
        clear_eq = self.deltaH * eq
        hospitalise = self.deltaI * i
        recover_i = self.gamma * i
        recover_h = self.gammaI * h

        d_s = -infection - quarantine_s + release_sq
        d_e = infection - onset - quarantine_e
        d_i = onset - hospitalise - recover_i
        d_sq = quarantine_s - release_sq
        d_eq = quarantine_e - clear_eq
        d_h = hospitalise - recover_h
        d_r = recover_i + recover_h + clear_eq
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self):
        """Integrate the model and store the results as attributes.

        After the call, ``S, E, I, Sq, Eq, H, R`` and ``time`` are numpy arrays
        with one value per day from day 0 to day ``days``.
        """
        y0 = [
            self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0,
        ]
        traj = integrate_daily(self._rhs, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1)
        self.S = traj[:, 0]
        self.E = traj[:, 1]
        self.I = traj[:, 2]
        self.Sq = traj[:, 3]
        self.Eq = traj[:, 4]
        self.H = traj[:, 5]
        self.R = traj[:, 6]

    def to_dict(self):
        """Return the solved trajectories as a dictionary of numpy arrays.

        Raises
        ------
        RuntimeError
            If ``solve_ode`` has not been called yet.
        """
        if self.time is None:
            raise RuntimeError("solve_ode() must be called before to_dict()")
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
