"""Improved SEIR model with isolation (seven compartments, nine transition channels)."""

from __future__ import annotations

import numpy as np

from models.base import BaseModel
from validation import ParameterValidator


class IsolationSEIRModel(BaseModel):
    """SEIR model extended with isolation and hospital treatment.

    Compartments: S, E, I, R, Sq (isolated susceptible), Eq (isolated exposed),
    H (hospitalised). Transition channels (rates in 1/day):

        S  -> E   : beta * S * I / N           (infection)
        E  -> I   : sigma * E                  (incubation ends)
        I  -> R   : gamma * I                  (recovery without hospital)
        I  -> H   : deltaI * I                 (hospitalisation)
        H  -> R   : gammaI * H                 (recovery in hospital)
        S  -> Sq  : q * S                      (susceptible isolation)
        Sq -> S   : lambda_val * Sq            (release from isolation)
        E  -> Eq  : alpha * E                  (exposed isolation)
        Eq -> H   : deltaH * Eq                (isolated exposed become hospitalised)

    A rate of 0 disables the corresponding transition.
    """

    name = "IsolationSEIR"
    DEFAULTS = {
        "N": 58500000,
        "beta": 0.3,
        "sigma": 0.2,
        "gamma": 0.1,
        "q": 1e-6,
        "deltaI": 0.13,
        "gammaI": 0.007,
        "lambda_val": 0.05,
        "deltaH": 0.05,
        "alpha": 0.1,
        "S0": None,
        "E0": 200,
        "I0": 100,
        "Sq0": 0,
        "Eq0": 0,
        "H0": 0,
        "R0": 0,
        "days": 70,
        "dt": 0.1,
    }

    STATE_NAMES = ("S", "E", "I", "R", "Sq", "Eq", "H")

    def __init__(self, config=None) -> None:
        super().__init__(config)
        self.derive_susceptible(self.config, ["E0", "I0", "Sq0", "Eq0", "H0", "R0"])
        errors = ParameterValidator().validate("ISOLATION", self.config)
        ParameterValidator.raise_for_errors(errors)
        self.validation_warnings = [str(e) for e in errors]
        cfg = self.config
        for key in ("N", "beta", "sigma", "gamma", "q", "deltaI", "gammaI",
                    "lambda_val", "deltaH", "alpha"):
            setattr(self, key, float(cfg[key]))
        self.initial = np.array([float(cfg[k]) for k in
                                 ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.population_size = int(cfg["N"])
        self.time_steps = self.days
        self.time = None
        self.S = self.E = self.I = self.R = None
        self.Sq = self.Eq = self.H = None

    @classmethod
    def without_isolation(cls, config=None) -> dict:
        """Return a configuration with all isolation channels disabled (baseline)."""
        cfg = cls.merge_config(cls.DEFAULTS, config)
        cfg.update({"q": 0.0, "alpha": 0.0, "deltaH": 0.0, "lambda_val": 0.0})
        return cfg

    def _rhs(self, t: float, y: np.ndarray) -> np.ndarray:
        S, E, I, R, Sq, Eq, H = y
        infection = self.beta * S * I / self.N          # S -> E
        progression = self.sigma * E                    # E -> I
        recovery = self.gamma * I                       # I -> R
        hospitalisation = self.deltaI * I               # I -> H
        hospital_recovery = self.gammaI * H             # H -> R
        isolate_s = self.q * S                          # S -> Sq
        release_s = self.lambda_val * Sq                # Sq -> S
        isolate_e = self.alpha * E                      # E -> Eq
        hospitalise_eq = self.deltaH * Eq               # Eq -> H
        dS = -infection - isolate_s + release_s
        dE = infection - progression - isolate_e
        dI = progression - recovery - hospitalisation
        dR = recovery + hospital_recovery
        dSq = isolate_s - release_s
        dEq = isolate_e - hospitalise_eq
        dH = hospitalisation + hospitalise_eq - hospital_recovery
        return np.array([dS, dE, dI, dR, dSq, dEq, dH])

    def solve_ode(self) -> None:
        """Integrate the model; sets attributes S, E, I, Sq, Eq, H, R, time (one value per day)."""
        trajectory = self.integrate(self._rhs, self.initial, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = trajectory[:, 0].copy()
        self.E = trajectory[:, 1].copy()
        self.I = trajectory[:, 2].copy()
        self.R = trajectory[:, 3].copy()
        self.Sq = trajectory[:, 4].copy()
        self.Eq = trajectory[:, 5].copy()
        self.H = trajectory[:, 6].copy()
