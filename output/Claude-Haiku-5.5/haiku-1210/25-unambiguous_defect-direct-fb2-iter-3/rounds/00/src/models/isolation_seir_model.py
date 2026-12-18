"""Improved SEIR model with isolation mechanisms (seven compartments).

Compartments (in state-vector order):
    S   susceptible
    E   exposed (latent, not yet infectious)
    I   infectious (symptomatic / confirmed)
    Sq  susceptible in isolation
    Eq  exposed in isolation
    H   hospitalised
    R   recovered

Transitions (rates per day):
    S  -> E   beta * S * I / N         (infection)
    S  -> Sq  q * S                    (susceptible isolation, rate q)
    Sq -> S   alpha * Sq               (release from isolation, rate alpha)
    E  -> I   sigma * E                (onset of infectiousness)
    E  -> Eq  lambda_val * E           (exposed isolation, rate lambda_val)
    Eq -> I   deltaH * Eq              (isolated exposed become infectious, rate deltaH)
    I  -> H   deltaI * I               (hospitalisation, rate deltaI)
    I  -> R   gamma * I                (recovery, rate gamma)
    H  -> R   gammaI * H               (hospital recovery, rate gammaI)

Individuals in isolation do not transmit or receive infection. A rate of 0
disables the corresponding transition.
"""

import numpy as np
from scipy.integrate import solve_ivp

from models.common import (
    check_days,
    check_dt,
    check_nonnegative,
    check_population_split,
    check_positive,
)

COMPARTMENTS = ("S", "E", "I", "Sq", "Eq", "H", "R")

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.25,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.1,
    "alpha": 0.02,
    "E0": 0,
    "I0": 1,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
             "lambda_val", "deltaH", "alpha")


class IsolationSEIRModel:
    """Seven-compartment SEIR model with susceptible and exposed isolation."""

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user)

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
        s0 = user.get("S0")
        if s0 is None:
            s0 = self.N - (self.E0 + self.I0 + self.Sq0 + self.Eq0 + self.H0 + self.R0)
        self.S0 = check_nonnegative("S0", s0)
        check_population_split(
            self.N,
            {
                "S0": self.S0, "E0": self.E0, "I0": self.I0, "Sq0": self.Sq0,
                "Eq0": self.Eq0, "H0": self.H0, "R0": self.R0,
            },
        )

        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        self.t = np.arange(self.days + 1, dtype=float)

        # Populated by solve_ode().
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def _initial_state(self):
        return np.array(
            [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0],
            dtype=float,
        )

    def _rhs(self, t, y):
        """Right-hand side of the seven-compartment system."""
        s, e, i, sq, eq, h, r = y
        n_pop = self.N

        infection = self.beta * s * i / n_pop
        q_flow = self.q * s
        release = self.alpha * sq
        exposed_iso = self.lambda_val * e
        progress = self.sigma * e
        iso_progress = self.deltaH * eq
        hospitalisation = self.deltaI * i
        recovery = self.gamma * i
        hosp_recovery = self.gammaI * h

        d_s = -infection - q_flow + release
        d_e = infection - exposed_iso - progress
        d_i = progress + iso_progress - hospitalisation - recovery
        d_sq = q_flow - release
        d_eq = exposed_iso - iso_progress
        d_h = hospitalisation - hosp_recovery
        d_r = recovery + hosp_recovery
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self):
        """Integrate the model and set the attributes S, E, I, Sq, Eq, H, R.

        Each attribute is a numpy array with one value per day (day 0..days).
        """
        sol = solve_ivp(
            self._rhs,
            (0.0, float(self.days)),
            self._initial_state(),
            t_eval=self.t,
            method="LSODA",
            rtol=1e-8,
            atol=1e-10,
            max_step=self.dt,
        )
        if not sol.success or sol.y.shape[1] != self.t.size:
            raise RuntimeError(f"isolation SEIR integration failed: {sol.message}")

        values = np.maximum(sol.y, 0.0)
        self.S, self.E, self.I, self.Sq, self.Eq, self.H, self.R = values

    def get_results(self):
        """Return the solved trajectories as a dictionary.

        Raises:
            RuntimeError: if solve_ode() has not been called.
        """
        if self.S is None:
            raise RuntimeError("call solve_ode() before get_results()")
        result = {"time": self.t.copy()}
        for name in COMPARTMENTS:
            result[name] = np.asarray(getattr(self, name)).copy()
        return result
