"""Susceptible-Exposed-Infectious-Recovered (SEIR) model."""
from __future__ import annotations

from typing import Optional

import numpy as np

import validation as val
from models.base_model import CompartmentModel, rk4_integrate, time_axis

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "contact_rate": 20.0,
    "S0": None,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "infectious_during_latency": False,
}


def build_seir_config(config: Optional[dict] = None) -> dict:
    """Merge user values into the defaults. ``r`` is accepted as an alias of
    ``contact_rate``; S0 is derived from the population when not given."""
    cfg = dict(DEFAULT_CONFIG)
    user = dict(config or {})
    if "r" in user and "contact_rate" not in user:
        user["contact_rate"] = user.pop("r")
    cfg.update(user)
    if cfg["S0"] is None:
        cfg["S0"] = cfg["N"] - cfg["E0"] - cfg["I0"] - cfg["R0"]
    return cfg


def validate_seir_config(cfg: dict) -> list:
    """Return validation results for an SEIR configuration."""
    results = [
        val.check_population(cfg["N"]),
        val.check_non_negative("beta (transmission rate)", cfg["beta"]),
        val.check_positive("sigma (incubation-to-infectious rate)", cfg["sigma"]),
        val.check_positive("gamma (recovery rate)", cfg["gamma"]),
        val.check_non_negative("contact_rate (r)", cfg["contact_rate"]),
        val.check_time_parameters(cfg["days"], cfg["dt"]),
    ]
    if results[0].isValid:
        results.append(
            val.check_initial_conditions(
                int(cfg["N"]),
                {"S0": cfg["S0"], "E0": cfg["E0"], "I0": cfg["I0"], "R0": cfg["R0"]},
            )
        )
    return results


class SEIRModel(CompartmentModel):
    """SEIR model with force of infection beta*r*S*(I + k*E)/N.

    k = 1 when exposed individuals are infectious during the latent period
    (``infectious_during_latency``), otherwise k = 0.
    """

    def __init__(self, config: Optional[dict] = None) -> None:
        cfg = build_seir_config(config)
        val.ensure_valid(validate_seir_config(cfg))
        super().__init__("SEIR", cfg["N"], cfg["days"], cfg["dt"])
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.contact_rate = float(cfg["contact_rate"])
        self.infectious_during_latency = bool(cfg["infectious_during_latency"])
        self.latent_infectiousness = 1.0 if self.infectious_during_latency else 0.0
        self.S0 = float(cfg["S0"])
        self.E0 = float(cfg["E0"])
        self.I0 = float(cfg["I0"])
        self.initial_recovered = float(cfg["R0"])
        # Next-generation estimate: exposed (if infectious) for 1/sigma days, then infectious for 1/gamma days.
        self.basic_reproduction_number = self.beta * self.contact_rate * (
            self.latent_infectiousness / self.sigma + 1.0 / self.gamma
        )
        self.config = cfg

    def _derivative(self, y: np.ndarray) -> np.ndarray:
        s, e, i, r = y
        force = self.beta * self.contact_rate * s * (i + self.latent_infectiousness * e) / self.N
        return np.array([
            -force,
            force - self.sigma * e,
            self.sigma * e - self.gamma * i,
            self.gamma * i,
        ])

    def run_simulation(self) -> dict:
        """Simulate; returns S, E, I, R, time arrays and the basic reproduction number."""
        initial = [self.S0, self.E0, self.I0, self.initial_recovered]
        states = rk4_integrate(self._derivative, initial, self.simulation_days, self.time_step)
        return {
            "time": time_axis(self.simulation_days),
            "S": states[:, 0].copy(),
            "E": states[:, 1].copy(),
            "I": states[:, 2].copy(),
            "R": states[:, 3].copy(),
            "R0_basic": float(self.basic_reproduction_number),
        }
