"""Improved SEIR model with isolation mechanisms (seven compartments).

Compartments: S (susceptible), E (exposed), I (infectious), R (recovered),
Sq (isolated susceptible), Eq (isolated exposed), H (hospital treatment).

Flows:
    S  -> E  : beta * S * I / N           (infection)
    S  -> Sq : q * S * I                  (isolation of susceptibles)
    Sq -> S  : alpha * Sq                 (release from isolation)
    E  -> I  : sigma * E                  (incubation ends)
    E  -> Eq : lambda_val * E             (isolation of exposed)
    Eq -> H  : deltaH * Eq                (isolated exposed hospitalized)
    I  -> H  : deltaI * I                 (hospitalization)
    I  -> R  : gamma * I                  (recovery without hospital)
    H  -> R  : gammaI * H                 (recovery in hospital)
A rate of 0 disables the corresponding flow.
"""

import numpy as np

from numerics import integrate_rk4
from validation import (
    check_population,
    check_rate,
    check_time,
    is_finite_number,
    raise_on_errors,
)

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
    "alpha": 0.02,
    "S0": 9989,
    "E0": 10,
    "I0": 1,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}

RATE_NAMES = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
              "lambda_val", "deltaH", "alpha")
STATE_NAMES = ("S", "E", "I", "R", "Sq", "Eq", "H")


class IsolationSEIRModel:
    """SEIR model extended with isolation and hospital compartments."""

    def __init__(self, config):
        user = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user)
        # If only N is supplied, derive S0 so that all initial compartments sum to N.
        if "S0" not in user and all(
            is_finite_number(cfg[k])
            for k in ("N", "E0", "I0", "Sq0", "Eq0", "H0", "R0")
        ):
            cfg["S0"] = cfg["N"] - (cfg["E0"] + cfg["I0"] + cfg["Sq0"]
                                    + cfg["Eq0"] + cfg["H0"] + cfg["R0"])
        self.config = cfg
        for key in list(RATE_NAMES) + ["N", "S0", "E0", "I0", "Sq0", "Eq0",
                                        "H0", "R0", "days", "dt"]:
            setattr(self, key, cfg[key])
        self.validate_parameters()

    def validate_parameters(self):
        """Raise ValueError listing every invalid parameter."""
        errors = []
        errors += check_population(self.N, {
            "S0": self.S0, "E0": self.E0, "I0": self.I0, "Sq0": self.Sq0,
            "Eq0": self.Eq0, "H0": self.H0, "R0": self.R0,
        })
        for name in RATE_NAMES:
            errors += check_rate(f"rate {name}", getattr(self, name))
        errors += check_time(self.days, self.dt)
        raise_on_errors("isolation SEIR", errors)

    def _rhs(self, y):
        """Right-hand side of the seven-compartment system."""
        s, e, i, r, sq, eq, h = y
        n = self.N
        infection = self.beta * s * i / n
        iso_s = self.q * s * i
        release_s = self.alpha * sq
        progression = self.sigma * e
        iso_e = self.lambda_val * e
        hosp_e = self.deltaH * eq
        hosp_i = self.deltaI * i
        rec_i = self.gamma * i
        rec_h = self.gammaI * h
        return np.array([
            -infection - iso_s + release_s,          # dS
            infection - progression - iso_e,         # dE
            progression - hosp_i - rec_i,            # dI
            rec_i + rec_h,                           # dR
            iso_s - release_s,                       # dSq
            iso_e - hosp_e,                          # dEq
            hosp_i + hosp_e - rec_h,                 # dH
        ])

    def solve_ode(self):
        """Integrate the system and set attributes S, E, I, R, Sq, Eq, H.

        Returns a dict with the same seven arrays (one value per day).
        """
        self.validate_parameters()
        y0 = [self.S0, self.E0, self.I0, self.R0, self.Sq0, self.Eq0, self.H0]
        traj = integrate_rk4(self._rhs, y0, self.days, self.dt)
        for idx, name in enumerate(STATE_NAMES):
            setattr(self, name, traj[:, idx])
        return {name: getattr(self, name) for name in STATE_NAMES}
