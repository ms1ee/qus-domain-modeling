"""SEIR model with isolation mechanisms (susceptible isolation Sq, exposed
isolation Eq and hospital treatment H).

Compartments: S, E, I, Sq, Eq, H, R. Transitions (rates per day)::

    S  -> E   beta * S * I / N        (infection)
    S  -> Sq  q * S                   (isolation of susceptibles)
    Sq -> S   alpha * Sq              (release from isolation)
    E  -> I   sigma * E               (onset of infectiousness)
    E  -> Eq  lambda_val * E          (isolation of exposed)
    Eq -> R   gamma * Eq              (recovery of isolated exposed)
    I  -> H   deltaI * I              (hospitalisation)
    I  -> R   gammaI * I              (recovery of infectious)
    H  -> R   deltaH * H              (discharge from hospital)

A rate of 0 disables the corresponding transition. Integration uses the
explicit Euler method with ``1/dt`` sub-steps per day; states are clipped at 0.
"""

import numpy as np

from .validation import ParameterValidator

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.25,
    "sigma": 0.2,
    "gamma": 0.05,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.1,
    "alpha": 0.02,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")
COMPARTMENT_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


class IsolationSEIRModel:
    """SEIR model with susceptible isolation, exposed isolation and hospitalisation."""

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user)
        if "S0" not in user:
            try:
                cfg["S0"] = cfg["N"] - sum(cfg[k] for k in COMPARTMENT_KEYS[1:])
            except TypeError:
                pass  # validation reports the bad value
        for key in DEFAULT_CONFIG:
            setattr(self, key, cfg[key])
        self._validate()

    def _validate(self):
        """Validate every rate, compartment and time parameter."""
        validator = ParameterValidator()
        self.N = validator.positive_integer("N", self.N)
        for key in RATE_KEYS:
            setattr(self, key, validator.non_negative(key, getattr(self, key)))
        for key in COMPARTMENT_KEYS:
            setattr(self, key, validator.non_negative(key, getattr(self, key)))
        self.days, self.dt, self.steps_per_day = validator.time_parameters(self.days, self.dt)
        validator.population(self.N, {key: getattr(self, key) for key in COMPARTMENT_KEYS})

    def _rhs(self, y):
        """Time derivative of the state vector [S, E, I, Sq, Eq, H, R]."""
        s, e, i, sq, eq, h, r = y
        f_se = self.beta * s * i / self.N      # infection
        f_sq = self.q * s                      # isolate susceptibles
        f_qs = self.alpha * sq                 # release isolated susceptibles
        f_ei = self.sigma * e                  # exposed become infectious
        f_eq = self.lambda_val * e             # isolate exposed
        f_qr = self.gamma * eq                 # isolated exposed recover
        f_ih = self.deltaI * i                 # hospitalise infectious
        f_ir = self.gammaI * i                 # infectious recover
        f_hr = self.deltaH * h                 # discharge from hospital
        return np.array([
            -f_se - f_sq + f_qs,
            f_se - f_ei - f_eq,
            f_ei - f_ih - f_ir,
            f_sq - f_qs,
            f_eq - f_qr,
            f_ih - f_hr,
            f_ir + f_hr + f_qr,
        ])

    def solve_ode(self):
        """Integrate the model.

        Sets the attributes S, E, I, Sq, Eq, H, R (numpy arrays, one value per
        day from day 0 to ``days``) and ``time``. Returns the same arrays as a dict.
        """
        self._validate()
        h = 1.0 / self.steps_per_day
        y = np.array([float(getattr(self, k)) for k in COMPARTMENT_KEYS[:]
                      ], dtype=float)
        hist = np.empty((self.days + 1, 7))
        hist[0] = y
        for day in range(1, self.days + 1):
            for _ in range(self.steps_per_day):
                y = np.maximum(y + h * self._rhs(y), 0.0)
            hist[day] = y
        self.S, self.E, self.I = hist[:, 0].copy(), hist[:, 1].copy(), hist[:, 2].copy()
        self.Sq, self.Eq = hist[:, 3].copy(), hist[:, 4].copy()
        self.H, self.R = hist[:, 5].copy(), hist[:, 6].copy()
        self.time = np.arange(self.days + 1)
        return {
            "S": self.S, "E": self.E, "I": self.I, "Sq": self.Sq,
            "Eq": self.Eq, "H": self.H, "R": self.R, "time": self.time,
        }
