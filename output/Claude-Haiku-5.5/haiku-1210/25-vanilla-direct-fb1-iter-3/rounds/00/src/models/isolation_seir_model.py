"""Seven-state SEIR model with isolation mechanisms.

States: S, E, I, Sq (susceptible in isolation), Eq (exposed in isolation),
H (hospitalised), R (removed).

Transitions and rates:
    S  -> E   beta * S * I / N           (infection)
    S  -> Sq  q * S * I                  (susceptible isolation)
    Sq -> S   lambda_val * Sq            (release from isolation)
    E  -> I   sigma * E                  (onset of infectiousness)
    E  -> Eq  q * E * I                  (exposed isolation)
    Eq -> E   alpha * Eq                 (release of isolated exposed)
    Eq -> H   deltaH * Eq                (isolated exposed hospitalised)
    I  -> H   deltaI * I                 (hospitalisation)
    I  -> R   gamma * I                  (recovery of infectious)
    H  -> R   gammaI * H                 (recovery of hospitalised)
"""

from __future__ import annotations

import logging

import numpy as np

import config as project_config
import validation
from models._integrator import integrate_rk4

logger = logging.getLogger(__name__)

_PARAM_KEYS = ("N", "beta", "sigma", "gamma", "q", "deltaI", "gammaI",
               "lambda_val", "deltaH", "alpha", "days", "dt")


class IsolationSEIRModel:
    """Isolation SEIR model; ``solve_ode`` stores daily arrays as attributes."""

    def __init__(self, config=None):
        params = project_config.resolve_config(
            "isolation_seir", config, derive_s0_from=("E0", "I0", "Sq0", "Eq0", "H0", "R0"))
        validation.validate_isolation_config(params)
        self.config = params
        for key in _PARAM_KEYS:
            setattr(self, key, params[key])
        self.days = int(params["days"])
        self.dt = float(params["dt"])
        self.S0 = float(params["S0"])
        self.E0 = float(params["E0"])
        self.I0 = float(params["I0"])
        self.Sq0 = float(params["Sq0"])
        self.Eq0 = float(params["Eq0"])
        self.H0 = float(params["H0"])
        self.R0 = float(params["R0"])
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def _derivatives(self, y: np.ndarray) -> np.ndarray:
        S, E, I, Sq, Eq, H, R = y
        N = self.N
        infection = self.beta * S * I / N
        iso_s = self.q * S * I
        iso_e = self.q * E * I
        release_s = self.lambda_val * Sq
        progression = self.sigma * E
        release_e = self.alpha * Eq
        hosp_eq = self.deltaH * Eq
        hosp_i = self.deltaI * I
        recover_i = self.gamma * I
        recover_h = self.gammaI * H
        dS = -infection - iso_s + release_s
        dE = infection - progression - iso_e + release_e
        dI = progression - hosp_i - recover_i
        dSq = iso_s - release_s
        dEq = iso_e - release_e - hosp_eq
        dH = hosp_i + hosp_eq - recover_h
        dR = recover_i + recover_h
        return np.array([dS, dE, dI, dSq, dEq, dH, dR])

    def solve_ode(self) -> None:
        """Integrate the model and set attributes S, E, I, Sq, Eq, H, R (one value per day)."""
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        y = integrate_rk4(self._derivatives, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1)
        self.S, self.E, self.I = y[:, 0].copy(), y[:, 1].copy(), y[:, 2].copy()
        self.Sq, self.Eq, self.H = y[:, 3].copy(), y[:, 4].copy(), y[:, 5].copy()
        self.R = y[:, 6].copy()
        issues = validation.check_result_consistency(
            {"S": self.S, "E": self.E, "I": self.I, "Sq": self.Sq,
             "Eq": self.Eq, "H": self.H, "R": self.R}, self.N)
        for issue in issues:
            logger.warning("isolation SEIR result consistency: %s", issue)
