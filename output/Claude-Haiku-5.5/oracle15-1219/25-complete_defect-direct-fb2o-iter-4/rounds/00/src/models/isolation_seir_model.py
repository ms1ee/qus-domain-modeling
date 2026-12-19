"""Seven-compartment SEIR model with isolation and hospitalisation.

Compartments: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised), R.

Transitions (rates are per day):
  S  -> E   beta * S * I / N           (infection)
  S  -> Sq  q * S                      (susceptible isolation)
  Sq -> S   lambda_val * Sq            (release from isolation)
  E  -> I   sigma * E                  (onset of infectiousness)
  E  -> Eq  q * E                      (exposed isolation)
  Eq -> E   alpha * Eq                 (release from exposed isolation)
  I  -> R   gammaI * I                 (recovery)
  I  -> H   deltaI * I                 (hospitalisation)
  H  -> R   deltaH * H                 (recovery in hospital)

A rate of 0 disables the corresponding transition. ``gamma`` is stored for
the baseline SEIR comparison (see ``baseline_config``); it is not used in
the isolation ODE.
"""

import numpy as np

from models.base import merge_config, rk4_integrate
from validation import (check_days, check_dt, check_nonnegative,
                        check_population, check_positive)

DEFAULT_CONFIG = {
    "N": 1000000,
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
    "E0": 20,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")


class IsolationSEIRModel:
    """Seven-compartment SEIR model with isolation, solved with RK4."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.sigma = check_nonnegative("sigma", cfg["sigma"])
        self.gamma = check_nonnegative("gamma", cfg["gamma"])
        self.q = check_nonnegative("q", cfg["q"])
        self.deltaI = check_nonnegative("deltaI", cfg["deltaI"])
        self.gammaI = check_nonnegative("gammaI", cfg["gammaI"])
        self.lam = check_nonnegative("lambda_val", cfg["lambda_val"])
        self.deltaH = check_nonnegative("deltaH", cfg["deltaH"])
        self.alpha = check_nonnegative("alpha", cfg["alpha"])
        self.E0 = check_nonnegative("E0", cfg["E0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.Sq0 = check_nonnegative("Sq0", cfg["Sq0"])
        self.Eq0 = check_nonnegative("Eq0", cfg["Eq0"])
        self.H0 = check_nonnegative("H0", cfg["H0"])
        self.R0 = check_nonnegative("R0", cfg["R0"])
        if cfg.get("S0") is None:
            self.S0 = (self.N - self.E0 - self.I0 - self.Sq0 - self.Eq0
                       - self.H0 - self.R0)
        else:
            self.S0 = check_nonnegative("S0", cfg["S0"])
        check_population(self.N, {
            "S0": self.S0, "E0": self.E0, "I0": self.I0, "Sq0": self.Sq0,
            "Eq0": self.Eq0, "H0": self.H0, "R0": self.R0})
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        self.time = None
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def baseline_config(self):
        """Return an SEIR configuration matching this model's population.

        Used for comparisons against the standard model without isolation.
        """
        return {
            "N": self.N, "beta": self.beta, "sigma": self.sigma,
            "gamma": self.gamma, "E0": self.E0, "I0": self.I0,
            "R0": self.R0, "S0": self.N - self.E0 - self.I0 - self.R0,
            "days": self.days, "dt": self.dt,
        }

    def _derivatives(self, t, y):
        """Right-hand side of the seven-compartment ODE system."""
        s_pop, e_pop, i_pop, sq, eq, h_pop, r_pop = y
        infection = self.beta * s_pop * i_pop / self.N
        iso_s = self.q * s_pop
        rel_s = self.lam * sq
        iso_e = self.q * e_pop
        rel_e = self.alpha * eq
        progress = self.sigma * e_pop
        recover_i = self.gammaI * i_pop
        hosp = self.deltaI * i_pop
        recover_h = self.deltaH * h_pop
        return np.array([
            -infection - iso_s + rel_s,                 # S
            infection - progress - iso_e + rel_e,       # E
            progress - recover_i - hosp,                # I
            iso_s - rel_s,                              # Sq
            iso_e - rel_e,                              # Eq
            hosp - recover_h,                           # H
            recover_i + recover_h,                      # R
        ])

    def solve_ode(self):
        """Integrate the model and store the compartments as attributes.

        After the call, the attributes S, E, I, Sq, Eq, H, R and time hold
        numpy arrays with one value per day (day 0..days).
        """
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0,
              self.R0]
        y = rk4_integrate(self._derivatives, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = y[:, 0].copy()
        self.E = y[:, 1].copy()
        self.I = y[:, 2].copy()
        self.Sq = y[:, 3].copy()
        self.Eq = y[:, 4].copy()
        self.H = y[:, 5].copy()
        self.R = y[:, 6].copy()
