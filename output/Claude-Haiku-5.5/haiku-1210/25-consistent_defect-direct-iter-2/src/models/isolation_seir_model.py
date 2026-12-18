"""Improved SEIR model with isolation mechanisms (seven compartments).

Compartments: S, E, I, R, Sq (isolated susceptibles), Eq (isolated exposed), H (hospitalised).

Transitions and rates:
    S  -> E  : beta * S * I / N         (infection by infectious individuals)
    S  -> Sq : q * S                     (susceptible isolation, rate q)
    Sq -> S  : lambda_val * Sq           (release from isolation)
    E  -> I  : sigma * E                 (incubation ends)
    E  -> Eq : alpha * E                 (exposed isolation)
    Eq -> I  : deltaH * Eq               (isolated exposed become infectious)
    I  -> H  : deltaI * I                (hospitalisation)
    I  -> R  : gamma * I                 (recovery)
    H  -> R  : gammaI * H                (recovery in hospital)

A rate of 0 disables the corresponding transition.
The total population N is conserved by construction.
"""

import numpy as np

from models.integrator import rk4_integrate
from models.validation import (
    check_non_negative,
    check_population,
    check_positive,
    check_time,
)

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")
INITIAL_KEYS = ("E0", "I0", "Sq0", "Eq0", "H0", "R0")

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
    "alpha": 0.05,
    "E0": 0,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 1,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}


class IsolationSEIRModel:
    """SEIR model with susceptible isolation, exposed isolation and hospital treatment."""

    def __init__(self, config=None):
        user = dict(config) if config else {}
        cfg = {**DEFAULT_CONFIG, **user}

        self.N = check_positive("Total population N", cfg["N"])
        for key in RATE_KEYS:
            setattr(self, key, check_non_negative(f"Rate {key}", cfg[key]))

        initial = {key: check_non_negative(f"Initial {key}", cfg[key]) for key in INITIAL_KEYS}
        if "S0" in user:
            initial["S0"] = check_non_negative("Initial S0", user["S0"])
        else:
            initial["S0"] = self.N - sum(initial.values())
        check_population(self.N, initial)
        for key, value in initial.items():
            setattr(self, key, value)

        self.days, self.dt = check_time(cfg["days"], cfg["dt"])
        self.config = cfg

        # Solution arrays (filled by solve_ode).
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = self.E = self.I = self.R = None
        self.Sq = self.Eq = self.H = None

    def _derivatives(self, y):
        """Right-hand side for state y = [S, E, I, R, Sq, Eq, H]."""
        s_val, e_val, i_val, _, sq_val, eq_val, _ = y
        infection = self.beta * s_val * i_val / self.N
        susceptible_isolation = self.q * s_val
        susceptible_release = self.lambda_val * sq_val
        exposed_isolation = self.alpha * e_val
        exposed_to_infectious = self.deltaH * eq_val
        progression = self.sigma * e_val
        hospitalisation = self.deltaI * i_val
        recovery = self.gamma * i_val
        hospital_recovery = self.gammaI * y[6]

        d_s = -infection - susceptible_isolation + susceptible_release
        d_e = infection - progression - exposed_isolation
        d_i = progression + exposed_to_infectious - hospitalisation - recovery
        d_r = recovery + hospital_recovery
        d_sq = susceptible_isolation - susceptible_release
        d_eq = exposed_isolation - exposed_to_infectious
        d_h = hospitalisation - hospital_recovery
        return np.array([d_s, d_e, d_i, d_r, d_sq, d_eq, d_h])

    def solve_ode(self):
        """Integrate the seven-compartment system.

        Sets the attributes S, E, I, Sq, Eq, H, R (numpy arrays, one value per day).
        """
        y0 = [self.S0, self.E0, self.I0, self.R0, self.Sq0, self.Eq0, self.H0]
        traj = rk4_integrate(self._derivatives, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.R = traj[:, 3].copy()
        self.Sq = traj[:, 4].copy()
        self.Eq = traj[:, 5].copy()
        self.H = traj[:, 6].copy()

    def conservation_error(self):
        """Maximum absolute deviation of the total population from N (data consistency check)."""
        if self.S is None:
            raise ValueError("solve_ode() must be called before checking conservation")
        total = self.S + self.E + self.I + self.R + self.Sq + self.Eq + self.H
        return float(np.max(np.abs(total - self.N)))
