"""Improved SEIR model with isolation mechanisms (seven compartments).

Compartments: S, E, I, Sq (susceptible in isolation), Eq (exposed in
isolation), H (hospitalised) and R.

Transitions:
  S  -> E   beta * S * I / N        (contact infection)
  S  -> Sq  q * S                   (isolation of susceptibles)
  Sq -> S   lambda_val * Sq         (release from isolation)
  E  -> I   sigma * E               (progression to infectious)
  E  -> Eq  alpha * E               (isolation of exposed)
  Eq -> R   deltaH * Eq             (isolated exposed cleared)
  I  -> H   deltaI * I              (hospitalisation)
  I  -> R   gamma * I               (natural recovery)
  H  -> R   gammaI * H              (recovery from hospital)

A rate of 0 disables the corresponding transition.
"""

import numpy as np

from .common import check_days, check_number, check_population, rk4_integrate

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.1,
    "alpha": 0.1,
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

INITIAL_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")
RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")


class IsolationSEIRModel:
    """Seven-state SEIR model with susceptible and exposed isolation."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        self.N = check_number("N", cfg["N"], allow_zero=False)
        for key in RATE_KEYS:
            setattr(self, key, check_number(key, cfg[key]))
        self.days = check_days(cfg["days"])
        self.dt = check_number("dt", cfg["dt"], allow_zero=False)

        initial = {key: check_number(key, cfg[key]) for key in INITIAL_KEYS}
        check_population(self.N, initial)
        total = sum(initial.values())
        if abs(total - self.N) > 1e-6 * self.N:
            raise ValueError(
                f"initial compartments sum to {total:g}, but N={self.N:g}"
            )
        self.y0 = np.array([initial[key] for key in INITIAL_KEYS], dtype=float)

        # Results populated by solve_ode().
        self.time = None
        self.S = self.E = self.I = None
        self.Sq = self.Eq = self.H = self.R = None

    def _rhs(self, y):
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, r = y
        infection = self.beta * s * i / self.N
        q_out = self.q * s
        release = self.lambda_val * sq
        progression = self.sigma * e
        isolate_exposed = self.alpha * e
        hospitalise = self.deltaI * i
        recover_i = self.gamma * i
        recover_h = self.gammaI * h
        clear_eq = self.deltaH * eq
        return np.array([
            -infection - q_out + release,              # S
            infection - progression - isolate_exposed,  # E
            progression - hospitalise - recover_i,      # I
            q_out - release,                            # Sq
            isolate_exposed - clear_eq,                 # Eq
            hospitalise - recover_h,                    # H
            recover_i + recover_h + clear_eq,           # R
        ])

    def solve_ode(self):
        """Integrate the model and set the attributes S, E, I, Sq, Eq, H, R."""
        trajectory = rk4_integrate(self._rhs, self.y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = trajectory[:, 0].copy()
        self.E = trajectory[:, 1].copy()
        self.I = trajectory[:, 2].copy()
        self.Sq = trajectory[:, 3].copy()
        self.Eq = trajectory[:, 4].copy()
        self.H = trajectory[:, 5].copy()
        self.R = trajectory[:, 6].copy()
