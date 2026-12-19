"""Seven-state SEIR model with isolation and hospital treatment.

States: S, E, I, R, Sq (isolated susceptibles), Eq (isolated exposed), H
(hospitalised infectious).

Flows (rates in per-day units):

1. S  -> E  : beta * S * I / N            (infection)
2. E  -> I  : sigma * E                   (incubation ends)
3. I  -> R  : gamma * I                   (recovery without hospital)
4. S  -> Sq : q * S * I                   (contact-based isolation of susceptibles)
5. E  -> Eq : q * E * I                   (contact-based isolation of exposed)
6. I  -> H  : deltaI * I                  (hospitalisation)
7. H  -> R  : gammaI * H                  (recovery in hospital)

Optional flows, each disabled when its rate is 0:

* Sq -> S : lambda_val * Sq   (release of isolated susceptibles)
* Eq -> E : deltaH * Eq       (release of isolated exposed)
* Eq -> H : alpha * Eq        (isolated exposed develop symptoms and are hospitalised)
"""

import numpy as np

from models.base import (
    EpidemicModel,
    check_initial_compartments,
    merge_config,
    require_number,
    rk4_integrate,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.02,
    "deltaH": 0.05,
    "alpha": 0.02,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}

STATE_NAMES = ("S", "E", "I", "R", "Sq", "Eq", "H")
RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
             "lambda_val", "deltaH", "alpha")


class IsolationSEIRModel(EpidemicModel):
    """SEIR model extended with isolation (Sq, Eq) and hospital (H) states."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        population = require_number("N", cfg["N"], positive=True)
        days = require_number("days", cfg["days"], positive=True)
        for key in RATE_KEYS:
            setattr(self, key, require_number(key, cfg[key], nonnegative=True))
        self.dt = require_number("dt", cfg["dt"], positive=True)
        if self.sigma <= 0 or self.gamma <= 0:
            raise ValueError("sigma and gamma must be > 0")
        self.initial_state = np.array([
            require_number("S0", cfg["S0"], nonnegative=True),
            require_number("E0", cfg["E0"], nonnegative=True),
            require_number("I0", cfg["I0"], nonnegative=True),
            require_number("R0", cfg["R0"], nonnegative=True),
            require_number("Sq0", cfg["Sq0"], nonnegative=True),
            require_number("Eq0", cfg["Eq0"], nonnegative=True),
            require_number("H0", cfg["H0"], nonnegative=True),
        ])
        check_initial_compartments(
            population, dict(zip(STATE_NAMES, self.initial_state))
        )
        super().__init__("IsolationSEIR", population, days)
        self.N = float(self.total_population)
        self.basic_reproduction_number = self.beta / self.gamma
        self.time = np.arange(self.simulation_days + 1, dtype=float)
        self.S = self.E = self.I = self.R = None
        self.Sq = self.Eq = self.H = None

    def _rhs(self, t, y):
        """Right-hand side of the seven-state system."""
        s, e, i, r, sq, eq, h = np.maximum(y, 0.0)
        new_infection = self.beta * s * i / self.N
        progression = self.sigma * e
        recovery = self.gamma * i
        susc_isolation = self.q * s * i
        exp_isolation = self.q * e * i
        hospitalisation = self.deltaI * i
        hospital_recovery = self.gammaI * h
        release_sq = self.lambda_val * sq
        release_eq = self.deltaH * eq
        exp_hospitalisation = self.alpha * eq

        ds = -new_infection + release_sq - susc_isolation
        de = new_infection - progression - exp_isolation + release_eq
        di = progression - recovery - hospitalisation
        dr = recovery + hospital_recovery
        dsq = susc_isolation - release_sq
        deq = exp_isolation - release_eq - exp_hospitalisation
        dh = hospitalisation + exp_hospitalisation - hospital_recovery
        return np.array([ds, de, di, dr, dsq, deq, dh])

    def solve_ode(self):
        """Integrate the model and store per-day arrays as attributes.

        Sets ``S, E, I, R, Sq, Eq, H`` and ``time``; returns None.
        """
        trajectory = rk4_integrate(
            self._rhs, self.initial_state, self.simulation_days, self.dt
        )
        self.time = np.arange(trajectory.shape[0], dtype=float)
        (self.S, self.E, self.I, self.R,
         self.Sq, self.Eq, self.H) = (trajectory[:, k] for k in range(7))
