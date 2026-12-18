"""Seven-state SEIR model with isolation (Sq, Eq), hospitalisation (H) and recovery.

States: S, E, I, Sq (isolated susceptibles), Eq (isolated exposed), H (hospitalised), R.

Transitions (rates per day):
    S  -> E    beta * S * I / N         (infection)
    E  -> I    sigma * E                (end of incubation)
    I  -> R    gamma * I                (natural recovery)
    I  -> H    deltaI * I               (hospitalisation)
    H  -> R    gammaI * H               (recovery in hospital)
    S  -> Sq   q * S * I                (isolation of susceptibles driven by contacts with infectious people)
    Sq -> S    lambda_val * Sq          (release from isolation; 0 disables)
    E  -> Eq   alpha * E                (isolation of exposed people; 0 disables)
    Eq -> R    deltaH * Eq              (quarantine clearance; 0 disables)
"""
from __future__ import annotations

from typing import Optional

import numpy as np

import validation as val
from models.base_model import CompartmentModel, rk4_integrate, time_axis

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.05,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.1,
    "alpha": 0.05,
    "S0": None,
    "E0": 0,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")


def build_isolation_config(config: Optional[dict] = None) -> dict:
    """Merge user values into defaults and derive S0 from the population."""
    cfg = dict(DEFAULT_CONFIG)
    if config:
        cfg.update(config)
    if cfg["S0"] is None:
        cfg["S0"] = cfg["N"] - cfg["E0"] - cfg["I0"] - cfg["Sq0"] - cfg["Eq0"] - cfg["H0"] - cfg["R0"]
    return cfg


def validate_isolation_config(cfg: dict) -> list:
    """Return validation results for the isolation SEIR configuration."""
    results = [val.check_population(cfg["N"])]
    for key in RATE_KEYS:
        results.append(val.check_non_negative(key, cfg[key]))
    results.append(val.check_time_parameters(cfg["days"], cfg["dt"]))
    if results[0].isValid:
        results.append(
            val.check_initial_conditions(
                int(cfg["N"]),
                {
                    "S0": cfg["S0"], "E0": cfg["E0"], "I0": cfg["I0"], "Sq0": cfg["Sq0"],
                    "Eq0": cfg["Eq0"], "H0": cfg["H0"], "R0": cfg["R0"],
                },
            )
        )
    return results


class IsolationSEIRModel(CompartmentModel):
    """Seven-state SEIR model with isolation and hospitalisation."""

    def __init__(self, config: Optional[dict] = None) -> None:
        cfg = build_isolation_config(config)
        val.ensure_valid(validate_isolation_config(cfg))
        super().__init__("IsolationSEIR", cfg["N"], cfg["days"], cfg["dt"])
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.q = float(cfg["q"])
        self.deltaI = float(cfg["deltaI"])
        self.gammaI = float(cfg["gammaI"])
        self.lambda_val = float(cfg["lambda_val"])
        self.deltaH = float(cfg["deltaH"])
        self.alpha = float(cfg["alpha"])
        self.initial_state_values = [
            float(cfg["S0"]), float(cfg["E0"]), float(cfg["I0"]), float(cfg["Sq0"]),
            float(cfg["Eq0"]), float(cfg["H0"]), float(cfg["R0"]),
        ]
        self.config = cfg
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def _derivative(self, y: np.ndarray) -> np.ndarray:
        s, e, i, sq, eq, h, r = y
        infection = self.beta * s * i / self.N
        progression = self.sigma * e
        natural_recovery = self.gamma * i
        hospitalisation = self.deltaI * i
        hospital_recovery = self.gammaI * h
        isolate_susceptible = self.q * s * i
        release_susceptible = self.lambda_val * sq
        isolate_exposed = self.alpha * e
        clear_quarantine = self.deltaH * eq
        return np.array([
            -infection - isolate_susceptible + release_susceptible,                       # S
            infection - progression - isolate_exposed,                                    # E
            progression - natural_recovery - hospitalisation,                             # I
            isolate_susceptible - release_susceptible,                                    # Sq
            isolate_exposed - clear_quarantine,                                           # Eq
            hospitalisation - hospital_recovery,                                          # H
            natural_recovery + hospital_recovery + clear_quarantine,                      # R
        ])

    def solve_ode(self) -> None:
        """Integrate the model; sets S, E, I, Sq, Eq, H, R and time attributes."""
        states = rk4_integrate(self._derivative, self.initial_state_values, self.simulation_days, self.time_step)
        self.time = time_axis(self.simulation_days)
        self.S = states[:, 0].copy()
        self.E = states[:, 1].copy()
        self.I = states[:, 2].copy()
        self.Sq = states[:, 3].copy()
        self.Eq = states[:, 4].copy()
        self.H = states[:, 5].copy()
        self.R = states[:, 6].copy()

    def run_simulation(self) -> dict:
        """Run ``solve_ode`` and return all compartments as a dictionary."""
        self.solve_ode()
        return {
            "time": self.time, "S": self.S, "E": self.E, "I": self.I,
            "Sq": self.Sq, "Eq": self.Eq, "H": self.H, "R": self.R,
        }
