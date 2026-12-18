"""SEIR model with isolation (quarantine) and hospital treatment compartments.

States: S, E, I, Sq (isolated susceptible), Eq (isolated exposed), H (hospitalised), R.

Transitions (rates per day):
    S  -> E   beta * S * I / N     infection by infectious individuals
    E  -> I   sigma * E            end of incubation
    I  -> R   gamma * I            recovery without hospitalisation
    I  -> H   deltaI * I           hospitalisation of infectious cases
    H  -> R   gammaI * H           recovery in hospital
    S  -> Sq  q * S                isolation of susceptibles
    Sq -> S   lambda_val * Sq      release from isolation
    E  -> Eq  q * E                isolation of exposed individuals
    Eq -> E   alpha * Eq           release of isolated exposed individuals
    Eq -> H   deltaH * Eq          isolated exposed who develop symptoms are hospitalised
A rate of 0 disables the corresponding transition.
"""

import numpy as np

from models.numerics import (check_nonnegative, check_population_total,
                             check_positive, integrate_rk4, merge_config,
                             validate_days)

DEFAULT_CONFIG = {
    "N": 58500000,
    "beta": 0.4,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.02,
    "alpha": 0.05,
    "S0": None,
    "E0": 0,
    "I0": 100,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation measures and hospital treatment."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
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

        self.E0 = check_nonnegative("E0", cfg["E0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.Sq0 = check_nonnegative("Sq0", cfg["Sq0"])
        self.Eq0 = check_nonnegative("Eq0", cfg["Eq0"])
        self.H0 = check_nonnegative("H0", cfg["H0"])
        self.R0 = check_nonnegative("R0", cfg["R0"])
        other = self.E0 + self.I0 + self.Sq0 + self.Eq0 + self.H0 + self.R0
        s0 = cfg["S0"] if cfg["S0"] is not None else self.N - other
        self.S0 = check_nonnegative("S0", s0)
        check_population_total(self.S0 + other, self.N, "IsolationSEIR initial state")

        self.days = validate_days(cfg["days"])
        self.dt = check_positive("dt", cfg["dt"])
        self.initial_state = np.array([self.S0, self.E0, self.I0, self.Sq0,
                                       self.Eq0, self.H0, self.R0])

        # Results, filled by solve_ode().
        self.time = None
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def _derivatives(self, y):
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, r = y
        infection = self.beta * s * i / self.N
        progression = self.sigma * e
        recovery_i = self.gamma * i
        hospitalise_i = self.deltaI * i
        recovery_h = self.gammaI * h
        isolate_s = self.q * s
        release_sq = self.lambda_val * sq
        isolate_e = self.q * e
        release_eq = self.alpha * eq
        hospitalise_eq = self.deltaH * eq

        ds = -infection - isolate_s + release_sq
        de = infection - progression - isolate_e + release_eq
        di = progression - recovery_i - hospitalise_i
        dsq = isolate_s - release_sq
        deq = isolate_e - release_eq - hospitalise_eq
        dh = hospitalise_i + hospitalise_eq - recovery_h
        dr = recovery_i + recovery_h
        return np.array([ds, de, di, dsq, deq, dh, dr])

    def solve_ode(self):
        """Integrate the model and set the attributes S, E, I, Sq, Eq, H, R and time."""
        traj = integrate_rk4(self._derivatives, self.initial_state, self.days, self.dt)
        traj = np.maximum(traj, 0.0)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
