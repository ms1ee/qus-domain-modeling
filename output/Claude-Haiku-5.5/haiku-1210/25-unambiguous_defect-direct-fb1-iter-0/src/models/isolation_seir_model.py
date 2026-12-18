"""Seven-state SEIR model with isolation of susceptible and exposed people.

States: S (susceptible), E (exposed), I (infectious), Sq (susceptible in
isolation), Eq (exposed in isolation), H (hospitalised) and R (removed).

Core transitions (rates per day; N is the total population):
  1. S  -> E  : beta * S * I / N      infection
  2. E  -> I  : sigma * E             onset of infectiousness
  3. I  -> R  : gamma * I             recovery
  4. S  -> Sq : q * S * I             isolation of susceptibles
  5. E  -> Eq : q * E * I             isolation of exposed people
  6. I  -> H  : deltaI * I            hospitalisation
  7. H  -> R  : gammaI * H            recovery in hospital
Auxiliary transitions (a rate of 0 disables them):
  a. Sq -> S  : lambda_val * Sq       release from susceptible isolation
  b. Eq -> E  : alpha * Eq            release of isolated exposed people
  c. Eq -> H  : deltaH * Eq           isolated exposed people become severe
"""

from __future__ import annotations

import logging

import numpy as np

from models.common import integrate_ode, merge_config
from validation import (check_number, check_population,
                        check_result_consistency)

logger = logging.getLogger(__name__)

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")
INITIAL_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")
RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val",
             "deltaH", "alpha")

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.01,
    "deltaH": 0.02,
    "alpha": 0.05,
    "S0": 9990,
    "E0": 0,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}


class IsolationSEIRModel:
    """SEIR model extended with isolation and hospital compartments."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_number("N", cfg["N"], minimum=0, strict_min=True)
        for key in RATE_KEYS:
            setattr(self, key, check_number(key, cfg[key], minimum=0))
        self.days = int(check_number("days", cfg["days"], minimum=0,
                                     strict_min=True))
        self.dt = check_number("dt", cfg["dt"], minimum=0, strict_min=True)
        self._initial = {key: check_number(key, cfg[key], minimum=0)
                         for key in INITIAL_KEYS}
        check_population(self.N, self._initial)
        # Results, populated by solve_ode().
        self.time = None
        for name in STATE_NAMES:
            setattr(self, name, None)

    def _derivatives(self, y):
        """Right-hand side of the seven-state ODE system."""
        s, e, i, sq, eq, h, r = (y[0], y[1], y[2], y[3], y[4], y[5], y[6])
        n_total = self.N
        infection = self.beta * s * i / n_total
        iso_s = self.q * s * i
        iso_e = self.q * e * i
        progression = self.sigma * e
        recovery = self.gamma * i
        hospitalisation = self.deltaI * i
        hosp_recovery = self.gammaI * h
        release_s = self.lambda_val * sq
        release_e = self.alpha * eq
        hosp_from_eq = self.deltaH * eq

        d_s = -infection - iso_s + release_s
        d_e = infection - progression - iso_e + release_e
        d_i = progression - recovery - hospitalisation
        d_sq = iso_s - release_s
        d_eq = iso_e - release_e - hosp_from_eq
        d_h = hospitalisation + hosp_from_eq - hosp_recovery
        d_r = recovery + hosp_recovery
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self):
        """Integrate the model and set attributes S, E, I, Sq, Eq, H, R, time.

        Each attribute is a numpy array with one value per day (day 0 to
        ``days`` inclusive).
        """
        y0 = [self._initial[key] for key in INITIAL_KEYS]
        traj = integrate_ode(self._derivatives, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        columns = [traj[:, k] for k in range(len(STATE_NAMES))]
        for name, values in zip(STATE_NAMES, columns):
            setattr(self, name, values)
        check_result_consistency(
            {name: getattr(self, name) for name in STATE_NAMES},
            compartments=STATE_NAMES, total=self.N)
