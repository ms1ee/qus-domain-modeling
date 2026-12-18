"""Seven-state SEIR model with susceptible isolation, exposed isolation and hospitalisation.

States: S (susceptible), E (exposed), I (infectious), Sq (isolated susceptible),
Eq (isolated exposed), H (hospitalised), R (recovered).

Core transitions (seven):
    1. S  -> E   beta * S * I / N        (infection)
    2. S  -> Sq  q * S                   (isolation of susceptibles)
    3. E  -> I   sigma * E               (incubation ends)
    4. E  -> Eq  alpha * E               (isolation of exposed)
    5. I  -> H   deltaI * I              (hospitalisation)
    6. I  -> R   gamma * I               (recovery without hospital)
    7. H  -> R   gammaI * H              (recovery in hospital)

Additional release transitions (rate 0 disables them):
    Sq -> S   lambda_val * Sq
    Eq -> E   deltaH * Eq
"""

import numpy as np

from .utils import (
    check_total,
    merge_config,
    require_days,
    require_non_negative,
    require_positive,
    require_time_step,
    rk4_integrate,
)

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
             "lambda_val", "deltaH", "alpha")
INITIAL_KEYS = ("E0", "I0", "Sq0", "Eq0", "H0", "R0")

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.5,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.05,
    "alpha": 0.1,
    "S0": None,   # None -> N minus all other initial compartments
    "E0": 0,
    "I0": 1,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation measures."""

    def __init__(self, config):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive("N", cfg["N"])
        self.params = {key: require_non_negative(key, cfg[key]) for key in RATE_KEYS}
        init = {key: require_non_negative(key, cfg[key]) for key in INITIAL_KEYS}
        s0 = cfg["S0"]
        if s0 is None:
            s0 = self.N - sum(init.values())
        init["S0"] = require_non_negative("S0", s0)
        check_total(sum(init.values()), self.N, "S0+E0+I0+Sq0+Eq0+H0+R0")
        self.initial_state = np.array([
            init["S0"], init["E0"], init["I0"], init["Sq0"],
            init["Eq0"], init["H0"], init["R0"],
        ], dtype=float)
        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])
        self.time = np.arange(self.days + 1, dtype=float)
        self.solution = None
        # Populated by solve_ode().
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def _derivative(self, y):
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, r = y
        p = self.params
        infection = p["beta"] * s * i / self.N
        susceptible_isolation = p["q"] * s
        progression = p["sigma"] * e
        exposed_isolation = p["alpha"] * e
        hospitalisation = p["deltaI"] * i
        recovery = p["gamma"] * i
        hospital_recovery = p["gammaI"] * h
        release_s = p["lambda_val"] * sq
        release_e = p["deltaH"] * eq
        return np.array([
            -infection - susceptible_isolation + release_s,
            infection - progression - exposed_isolation + release_e,
            progression - hospitalisation - recovery,
            susceptible_isolation - release_s,
            exposed_isolation - release_e,
            hospitalisation - hospital_recovery,
            recovery + hospital_recovery,
        ])

    def solve_ode(self):
        """Integrate the model and set the attributes S, E, I, Sq, Eq, H, R.

        Each attribute is a numpy array with one value per day (day 0..days).
        """
        traj = rk4_integrate(self._derivative, self.initial_state, self.days, self.dt)
        self.solution = traj
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
