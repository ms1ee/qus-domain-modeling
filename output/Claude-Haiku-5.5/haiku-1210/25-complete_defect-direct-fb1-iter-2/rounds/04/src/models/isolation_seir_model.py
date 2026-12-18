"""Improved SEIR model with isolation of susceptible and exposed people and
hospital treatment (seven states, nine transitions)."""

import numpy as np

from models.ode_utils import rk4_integrate, validate_time_settings
from validation import (check_compartment_total, check_consistency,
                        check_nonnegative, check_positive)

DEFAULT_CONFIG = {
    "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1,
    "q": 0.000001, "deltaI": 0.13, "gammaI": 0.007,
    "lambda_val": 0.02, "deltaH": 0.05, "alpha": 0.2,
    "E0": 0, "I0": 10, "Sq0": 0, "Eq0": 0, "H0": 0,
    "R0": 0, "days": 70, "dt": 0.1,
}

# Order of the state vector.
STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation.

    States: S (susceptible), E (exposed), I (infectious), Sq (isolated
    susceptible), Eq (isolated exposed), H (hospitalised), R (recovered).

    Transitions:
        S  -> E   beta * S * I / N   (only non-isolated infectious transmit)
        S  -> Sq  q * S              (susceptible isolation)
        Sq -> S   lambda_val * Sq    (release from isolation)
        E  -> I   sigma * E
        E  -> Eq  alpha * E          (exposed isolation)
        Eq -> I   sigma * Eq
        I  -> H   deltaI * I         (hospitalisation)
        I  -> R   gammaI * I         (recovery)
        H  -> R   deltaH * H         (recovery in hospital)

    A rate of 0 disables the corresponding transition. ``gamma`` is accepted
    for configuration compatibility; the recovery dynamics use ``gammaI``.
    If ``S0`` is not given it defaults to N minus all other initial counts.
    """

    def __init__(self, config=None):
        user = config or {}
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user)
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.sigma = check_nonnegative("sigma", cfg["sigma"])
        self.gamma = check_nonnegative("gamma", cfg["gamma"])
        self.q = check_nonnegative("q", cfg["q"])
        self.deltaI = check_nonnegative("deltaI", cfg["deltaI"])
        self.gammaI = check_nonnegative("gammaI", cfg["gammaI"])
        self.lambda_val = check_nonnegative("lambda_val", cfg["lambda_val"])
        self.deltaH = check_nonnegative("deltaH", cfg["deltaH"])
        self.alpha = check_nonnegative("alpha", cfg["alpha"])
        others = {
            "E": check_nonnegative("E0", cfg["E0"]),
            "I": check_nonnegative("I0", cfg["I0"]),
            "Sq": check_nonnegative("Sq0", cfg["Sq0"]),
            "Eq": check_nonnegative("Eq0", cfg["Eq0"]),
            "H": check_nonnegative("H0", cfg["H0"]),
            "R": check_nonnegative("R0", cfg["R0"]),
        }
        if "S0" in user:
            s0 = check_nonnegative("S0", user["S0"])
        else:
            s0 = self.N - sum(others.values())
        self.initial = {"S": s0, **others}
        self.days, self.dt = validate_time_settings(cfg["days"], cfg["dt"])
        check_compartment_total(self.N, self.initial)

        # Results, populated by solve_ode().
        self.time = None
        self.S = self.E = self.I = None
        self.Sq = self.Eq = self.H = self.R = None

    def _rhs(self, y):
        s, e, i, sq, eq, h, r = y
        infection = self.beta * s * i / self.N
        s_iso = self.q * s
        s_rel = self.lambda_val * sq
        e_iso = self.alpha * e
        e_to_i = self.sigma * e
        eq_to_i = self.sigma * eq
        i_hosp = self.deltaI * i
        i_rec = self.gammaI * i
        h_rec = self.deltaH * h
        return np.array([
            -infection - s_iso + s_rel,          # S
            infection - e_to_i - e_iso,          # E
            e_to_i + eq_to_i - i_hosp - i_rec,   # I
            s_iso - s_rel,                       # Sq
            e_iso - eq_to_i,                     # Eq
            i_hosp - h_rec,                      # H
            i_rec + h_rec,                       # R
        ])

    def solve_ode(self):
        """Integrate the model and set the attributes S, E, I, Sq, Eq, H, R
        (numpy arrays, one value per day from day 0 to day `days`) and time.
        """
        y0 = [self.initial[name] for name in STATE_NAMES]
        traj = rk4_integrate(self._rhs, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1)
        self.S = traj[:, 0]
        self.E = traj[:, 1]
        self.I = traj[:, 2]
        self.Sq = traj[:, 3]
        self.Eq = traj[:, 4]
        self.H = traj[:, 5]
        self.R = traj[:, 6]
        check_consistency(
            self.N,
            {name: traj[:, k] for k, name in enumerate(STATE_NAMES)},
        )
