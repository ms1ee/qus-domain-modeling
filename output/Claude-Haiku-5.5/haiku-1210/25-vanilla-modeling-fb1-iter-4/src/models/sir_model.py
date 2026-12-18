"""Susceptible-Infectious-Recovered (SIR) model with parameter validation."""
from __future__ import annotations

from typing import Optional

import numpy as np

import validation as val
from models.base_model import CompartmentModel, rk4_integrate, time_axis

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}


def build_sir_config(config: Optional[dict] = None) -> dict:
    """Merge user values into the defaults and derive S0 when it is not given."""
    cfg = dict(DEFAULT_CONFIG)
    if config:
        cfg.update(config)
    if cfg["S0"] is None:
        cfg["S0"] = cfg["N"] - cfg["I0"] - cfg["R0"]
    return cfg


def _gamma_check(gamma) -> val.ValidationResult:
    """gamma is a divisor in R0 = beta/gamma, so it must be strictly positive."""
    result = val.check_finite("gamma (recovery rate)", gamma)
    if not result.isValid:
        return result
    number = float(gamma)
    if number < 0:
        return val.ValidationResult(
            False, f"gamma (recovery rate) must not be negative, got {gamma}", val.ANOMALY_NEGATIVE
        )
    if number == 0:
        return val.ValidationResult(
            False,
            "gamma (recovery rate) must be > 0: the basic reproduction number R0 = beta/gamma "
            "is undefined (division by zero) when gamma = 0",
            val.ANOMALY_OUT_OF_RANGE,
        )
    return result


def validate_sir_config(cfg: dict) -> list:
    """Detect parameter anomalies: negative values, out-of-range rates, abnormal
    populations, abnormal initial conditions and incorrect time parameters."""
    results = [
        val.check_population(cfg["N"]),
        val.check_non_negative("beta (transmission rate)", cfg["beta"]),
        _gamma_check(cfg["gamma"]),
        val.check_time_parameters(cfg["days"], cfg["dt"]),
    ]
    if results[0].isValid:
        results.append(
            val.check_initial_conditions(
                int(cfg["N"]),
                {"S0": cfg["S0"], "I0": cfg["I0"], "R0": cfg["R0"]},
            )
        )
    return results


class SIRModel(CompartmentModel):
    """SIR model with dS = -beta*S*I/N, dI = beta*S*I/N - gamma*I, dR = gamma*I."""

    def __init__(self, config: Optional[dict] = None) -> None:
        cfg = build_sir_config(config)
        # Raises ValueError with specific messages for every detected anomaly.
        val.ensure_valid(validate_sir_config(cfg))
        super().__init__("SIR", cfg["N"], cfg["days"], cfg["dt"])
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.initial_recovered = float(cfg["R0"])
        # gamma > 0 is guaranteed by validation, so this division is safe.
        self.basic_reproduction_number = self.beta / self.gamma
        self.config = cfg

    @staticmethod
    def check_parameters(config: Optional[dict] = None) -> list:
        """Return all validation results without raising (for diagnostics)."""
        return validate_sir_config(build_sir_config(config))

    def _derivative(self, y: np.ndarray) -> np.ndarray:
        s, i, r = y
        infection = self.beta * s * i / self.N
        recovery = self.gamma * i
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self) -> dict:
        """Simulate; returns S, I, R and time arrays (one value per day)."""
        initial = [self.S0, self.I0, self.initial_recovered]
        states = rk4_integrate(self._derivative, initial, self.simulation_days, self.time_step)
        return {
            "time": time_axis(self.simulation_days),
            "S": states[:, 0].copy(),
            "I": states[:, 1].copy(),
            "R": states[:, 2].copy(),
        }
