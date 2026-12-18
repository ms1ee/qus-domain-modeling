"""Seven-state SEIR model with isolation measures.

States: S, E, I, Sq (isolated susceptible), Eq (isolated exposed), H (hospitalised), R.

Transitions (rates are per day):
    S  -> E    beta * S * I / N           infection
    S  -> Sq   q * S                      isolation of susceptibles
    Sq -> S    lambda_val * Sq            release from isolation
    E  -> I    sigma * E                  end of incubation
    E  -> Eq   q * E                      isolation of exposed individuals
    Eq -> E    alpha * Eq                 release of isolated exposed individuals
    Eq -> R    deltaH * Eq                clearance of isolated exposed individuals
    I  -> H    deltaI * I                 hospitalisation
    I  -> R    gammaI * I                 recovery of infectious individuals
    H  -> R    gamma * H                  discharge from hospital

A rate of 0 disables the corresponding transition (q = 0 gives the model without
isolation). Population is conserved by construction.
"""

import numpy as np

from config import DEFAULT_ISOLATION_CONFIG, merge_config
from numerics import rk4_integrate
from validation import (
    check_days,
    check_dt,
    check_non_negative,
    check_population,
    check_positive,
)


class IsolationSEIRModel:
    """SEIR model extended with isolation and hospital compartments."""

    def __init__(self, config=None):
        """Create the model.

        Args:
            config: optional dict overriding DEFAULT_ISOLATION_CONFIG. Keys: N, beta,
                sigma, gamma, q, deltaI, gammaI, lambda_val, deltaH, alpha, S0 (optional,
                computed from the other initial values when absent), E0, I0, Sq0, Eq0,
                H0, R0, days, dt.

        Raises:
            ValueError: if any parameter is invalid.
        """
        cfg = merge_config(DEFAULT_ISOLATION_CONFIG, config)
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.sigma = check_non_negative("sigma", cfg["sigma"])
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
        s0_value = cfg.get("S0")
        if s0_value is None:
            s0_value = self.N - (
                self.E0 + self.I0 + self.Sq0 + self.Eq0 + self.H0 + self.R0
            )
        self.S0 = check_non_negative("S0", s0_value)
        check_population(
            self.N,
            {
                "S0": self.S0,
                "E0": self.E0,
                "I0": self.I0,
                "Sq0": self.Sq0,
                "Eq0": self.Eq0,
                "H0": self.H0,
                "R0": self.R0,
            },
        )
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

    def _derivatives(self, state):
        """Return the time derivatives of [S, E, I, Sq, Eq, H, R]."""
        s_val, e_val, i_val, sq_val, eq_val, h_val, _ = state
        infection = self.beta * s_val * i_val / self.N
        iso_s = self.q * s_val
        release_sq = self.lambda_val * sq_val
        progression = self.sigma * e_val
        iso_e = self.q * e_val
        release_eq = self.alpha * eq_val
        clear_eq = self.deltaH * eq_val
        hospitalisation = self.deltaI * i_val
        recovery_i = self.gammaI * i_val
        discharge_h = self.gamma * h_val

        d_s = -infection - iso_s + release_sq
        d_e = infection - progression - iso_e + release_eq
        d_i = progression - hospitalisation - recovery_i
        d_sq = iso_s - release_sq
        d_eq = iso_e - release_eq - clear_eq
        d_h = hospitalisation - discharge_h
        d_r = recovery_i + discharge_h + clear_eq
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self):
        """Integrate the model and store one value per day in the attributes
        S, E, I, Sq, Eq, H, R (numpy arrays) and time (day index)."""
        initial = [
            self.S0,
            self.E0,
            self.I0,
            self.Sq0,
            self.Eq0,
            self.H0,
            self.R0,
        ]
        trajectory = rk4_integrate(self._derivatives, initial, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = trajectory[:, 0].copy()
        self.E = trajectory[:, 1].copy()
        self.I = trajectory[:, 2].copy()
        self.Sq = trajectory[:, 3].copy()
        self.Eq = trajectory[:, 4].copy()
        self.H = trajectory[:, 5].copy()
        self.R = trajectory[:, 6].copy()
