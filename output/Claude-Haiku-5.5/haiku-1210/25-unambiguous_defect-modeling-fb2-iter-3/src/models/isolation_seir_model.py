"""Seven-compartment SEIR model with isolation and hospitalization.

Compartments: S, E, I, R, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalized). Transitions and their rates:

* S -> E   : beta * r * S * I / N        (infection)
* E -> I   : sigma * E                    (progression)
* I -> R   : gamma * I                    (recovery)
* I -> H   : deltaI * I                   (hospitalization)
* H -> R   : gammaI * H                   (hospital recovery)
* S -> Sq  : S * min(q * N * I, cap)     (isolation driven by infectious
                                           contacts; per-capita rate q*N*I,
                                           capped for numerical stability)
* Sq -> S  : lambda_val * Sq              (release of isolated susceptibles)
* E -> Eq  : alpha * E                    (isolation of exposed individuals)
* Eq -> E  : deltaH * Eq                  (release of isolated exposed)

A rate of 0 disables the corresponding transition.
"""

import numpy as np

from .base import (
    check_compartments,
    check_days,
    check_non_negative,
    check_positive,
    check_time_step,
    merge_config,
    rk4_integrate,
)

# Upper bound on the per-capita isolation rate (per day). Keeps the RK4
# integrator stable for the chosen step sizes.
MAX_ISOLATION_RATE = 10.0

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "r": 20.0,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 1.0 / 14.0,
    "deltaH": 1.0 / 14.0,
    "alpha": 0.01,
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
    """Seven-state SEIR model with isolation of susceptible and exposed
    individuals and hospitalization of infectious individuals.

    Config keys: N, beta, sigma, gamma, q, deltaI, gammaI, lambda_val,
    deltaH, alpha, S0, E0, I0, Sq0, Eq0, H0, R0, days, dt (and r, the
    contact rate, default 20). ``S0`` defaults to the remaining population.
    """

    model_type = "IsolationSEIR"

    def __init__(self, config=None):
        user_cfg = merge_config({}, config)
        cfg = merge_config(DEFAULT_CONFIG, user_cfg)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.r = check_non_negative("r", cfg["r"])
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.gamma = check_non_negative("gamma", cfg["gamma"])
        self.q = check_non_negative("q", cfg["q"])
        self.deltaI = check_non_negative("deltaI", cfg["deltaI"])
        self.gammaI = check_non_negative("gammaI", cfg["gammaI"])
        self.lambda_val = check_non_negative("lambda_val", cfg["lambda_val"])
        self.deltaH = check_non_negative("deltaH", cfg["deltaH"])
        self.alpha = check_non_negative("alpha", cfg["alpha"])

        self.E0 = check_non_negative("E0", cfg["E0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.Sq0 = check_non_negative("Sq0", cfg["Sq0"])
        self.Eq0 = check_non_negative("Eq0", cfg["Eq0"])
        self.H0 = check_non_negative("H0", cfg["H0"])
        self.R0 = check_non_negative("R0", cfg["R0"])
        others = self.E0 + self.I0 + self.Sq0 + self.Eq0 + self.H0 + self.R0
        self.S0 = check_non_negative(
            "S0", user_cfg.get("S0", self.N - others)
        )
        check_compartments(
            self.N,
            {
                "S0": self.S0, "E0": self.E0, "I0": self.I0,
                "R0": self.R0, "Sq0": self.Sq0, "Eq0": self.Eq0,
                "H0": self.H0,
            },
        )
        self.days = check_days(cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        self.initial_state = np.array(
            [self.S0, self.E0, self.I0, self.R0,
             self.Sq0, self.Eq0, self.H0],
            dtype=float,
        )
        # Results, populated by solve_ode().
        self.time = None
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def _isolation_rate(self, i_val):
        """Per-capita isolation rate of susceptibles given I."""
        return min(self.q * self.N * i_val, MAX_ISOLATION_RATE)

    def _derivative(self, y):
        """Right-hand side of the seven-state system."""
        s_val, e_val, i_val, _, sq_val, eq_val, h_val = y
        infection = self.beta * self.r * s_val * i_val / self.N
        progression = self.sigma * e_val
        recovery = self.gamma * i_val
        hospitalization = self.deltaI * i_val
        hospital_recovery = self.gammaI * h_val
        isolate_s = self._isolation_rate(i_val) * s_val
        release_s = self.lambda_val * sq_val
        isolate_e = self.alpha * e_val
        release_e = self.deltaH * eq_val

        d_s = -infection - isolate_s + release_s
        d_e = infection - progression - isolate_e + release_e
        d_i = progression - recovery - hospitalization
        d_r = recovery + hospital_recovery
        d_sq = isolate_s - release_s
        d_eq = isolate_e - release_e
        d_h = hospitalization - hospital_recovery
        return np.array([d_s, d_e, d_i, d_r, d_sq, d_eq, d_h])

    def solve_ode(self):
        """Integrate the system and set the attributes S, E, I, Sq, Eq, H,
        R (numpy arrays, one value per day from day 0 to ``days``) and
        ``time``.
        """
        arr = rk4_integrate(
            self._derivative, self.initial_state, self.days, self.dt
        )
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = arr[:, 0].copy()
        self.E = arr[:, 1].copy()
        self.I = arr[:, 2].copy()
        self.R = arr[:, 3].copy()
        self.Sq = arr[:, 4].copy()
        self.Eq = arr[:, 5].copy()
        self.H = arr[:, 6].copy()
