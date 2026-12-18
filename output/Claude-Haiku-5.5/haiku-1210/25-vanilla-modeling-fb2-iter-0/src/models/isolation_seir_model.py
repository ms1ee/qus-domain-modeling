"""Improved SEIR model with isolation and hospital treatment.

Seven compartments: S, E, I (infectious), Sq (isolated susceptible),
Eq (isolated exposed), H (hospital treatment) and R.

Transitions (all rates per day):
    S  -> E   beta * S * I / N         infection
    E  -> I   sigma * E                progression to infectious
    I  -> R   gamma * I                recovery
    I  -> H   deltaI * I               hospitalisation
    H  -> R   gammaI * H               recovery in hospital
    S  -> Sq  q * S                    isolation of susceptibles
    Sq -> S   lambda_val * Sq          release from isolation
    E  -> Eq  q * E                    isolation of exposed
    Eq -> E   alpha * Eq               release of isolated exposed
    Eq -> I   deltaH * Eq              isolated exposed becoming infectious

Optional transitions (lambda_val, alpha, deltaH) are disabled when set to 0.
Isolated compartments (Sq, Eq) and hospitalised individuals (H) do not transmit.
"""

import numpy as np

from .base import Model, integrate_rk4, merge_config
from .validation import ParameterValidator

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")
STATE_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")
RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
             "lambda_val", "deltaH", "alpha")

DEFAULT_CONFIG = {
    "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1,
    "q": 0.000001, "deltaI": 0.13, "gammaI": 0.007,
    "lambda_val": 0.05, "deltaH": 0.0, "alpha": 0.05,
    "S0": 9990, "E0": 0, "I0": 10, "Sq0": 0, "Eq0": 0, "H0": 0, "R0": 0,
    "days": 70, "dt": 1.0,
}


class IsolationSEIRModel(Model):
    """SEIR model extended with isolation (Sq, Eq) and hospital (H) compartments."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        validator = ParameterValidator(cfg, "IsolationSEIR")
        validator.population("N")
        validator.time_parameters("days", "dt")
        validator.nonnegative(list(RATE_KEYS) + list(STATE_KEYS))
        validator.rate_range(list(RATE_KEYS), upper=1.0)
        validator.initial_sum(list(STATE_KEYS), "N")
        validator.raise_if_invalid()
        super().__init__("IsolationSEIR", cfg["days"], cfg["dt"])
        self.N = float(cfg["N"])
        for key in RATE_KEYS:
            setattr(self, key, float(cfg[key]))
        self.initial_state = [float(cfg[key]) for key in STATE_KEYS]
        self.time = None
        for name in STATE_NAMES:
            setattr(self, name, None)

    def _rhs(self, y):
        """Right-hand side of the seven-compartment isolation model."""
        s, e, i, sq, eq, h, r = y
        infection = self.beta * s * i / self.N
        d_s = -infection - self.q * s + self.lambda_val * sq
        d_e = infection - self.sigma * e - self.q * e + self.alpha * eq
        d_i = self.sigma * e + self.deltaH * eq - self.gamma * i - self.deltaI * i
        d_sq = self.q * s - self.lambda_val * sq
        d_eq = self.q * e - self.alpha * eq - self.deltaH * eq
        d_h = self.deltaI * i - self.gammaI * h
        d_r = self.gamma * i + self.gammaI * h
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self):
        """Integrate the model and set attributes S, E, I, Sq, Eq, H, R and time.

        Each attribute is a numpy array with one value per day (days + 1 values).
        """
        out = integrate_rk4(self._rhs, self.initial_state,
                            self.simulation_days, self.steps_per_day)
        for index, name in enumerate(STATE_NAMES):
            setattr(self, name, out[:, index].copy())
        self.time = np.arange(self.simulation_days + 1, dtype=float)
