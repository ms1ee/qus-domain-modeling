"""SIR (Susceptible-Infectious-Recovered) epidemic model with parameter validation.

Dynamics:
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
Basic reproduction number: R0 = beta / gamma.
"""

from __future__ import annotations

import numpy as np

from models.base_model import (
    EpidemicModel,
    merge_config,
    parse_numeric,
    raise_if_errors,
    time_errors,
    validate_compartments,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}

MAX_BETA = 10.0   # upper plausibility bound for the per-day transmission rate
MAX_GAMMA = 1.0   # recovery cannot exceed one recovery per day on average


def validate_sir_config(cfg: dict) -> list:
    """Detect parameter anomalies and return descriptive error messages.

    Detected anomaly classes: non-numeric values, negative values, division by
    zero (gamma = 0), out-of-range rates, abnormal initial conditions (sum
    mismatch, negative or impossible counts, no initial infection), population
    anomalies and incorrect time parameters.
    """
    values, errors = parse_numeric(cfg, ["N", "beta", "gamma", "S0", "I0", "R0"])
    errors.extend(time_errors(cfg.get("days"), cfg.get("dt")))
    if errors:
        return errors

    total = values["N"]
    beta = values["beta"]
    gamma = values["gamma"]

    # Population anomalies
    if total <= 0:
        errors.append(f"abnormal population: N must be positive, got {total:g}")
    elif total != int(total):
        errors.append(f"abnormal population: N must be an integer, got {total:g}")

    # Negative values
    if beta < 0:
        errors.append(f"negative transmission rate: beta must be >= 0, got {beta:g}")
    if gamma < 0:
        errors.append(f"negative recovery rate: gamma must be >= 0, got {gamma:g}")

    # Edge case: gamma = 0 would make R0 = beta/gamma divide by zero
    if gamma == 0:
        errors.append(
            "division by zero: gamma = 0 makes R0 = beta/gamma undefined and infected "
            "individuals never recover; use gamma > 0"
        )

    # Out-of-range values
    if beta > MAX_BETA:
        errors.append(f"out-of-range transmission rate: beta={beta:g} exceeds {MAX_BETA:g}")
    if gamma > MAX_GAMMA:
        errors.append(f"out-of-range recovery rate: gamma={gamma:g} exceeds {MAX_GAMMA:g} per day")

    # Abnormal initial conditions
    if values["I0"] == 0:
        errors.append("abnormal initial condition: I0 = 0, so the epidemic cannot start")
    errors.extend(
        validate_compartments(total, {"S": values["S0"], "I": values["I0"], "R": values["R0"]})
    )
    return errors


def compute_basic_reproduction_number(beta: float, gamma: float) -> float:
    """Return R0 = beta / gamma, raising ValueError for gamma = 0."""
    if gamma == 0:
        raise ValueError("division by zero: gamma = 0, R0 = beta/gamma is undefined")
    return beta / gamma


class SIRModel(EpidemicModel):
    """SIR model with validated parameters and RK4 integration."""

    def __init__(self, config=None) -> None:
        self.config = merge_config(DEFAULT_CONFIG, config)
        raise_if_errors(validate_sir_config(self.config))
        cfg = self.config
        super().__init__("SIR", cfg["days"], cfg["dt"])
        self.N = int(cfg["N"])
        self.total_population = self.N
        self.transmission_rate = float(cfg["beta"])
        self.beta = self.transmission_rate
        self.recovery_rate = float(cfg["gamma"])
        self.gamma = self.recovery_rate
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.initial_recovered = float(cfg["R0"])
        self.basic_reproduction_number = compute_basic_reproduction_number(self.beta, self.gamma)

    def _derivatives(self, state) -> np.ndarray:
        s, i, _r = state
        infection = self.beta * s * i / self.N
        recovery = self.gamma * i
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self) -> dict:
        """Simulate ``days`` days; returns S, I and R arrays (day 0 included)."""
        history = self.integrate(
            self._derivatives, [self.S0, self.I0, self.initial_recovered]
        )
        return {
            "time": np.arange(self.days + 1),
            "S": history[:, 0].copy(),
            "I": history[:, 1].copy(),
            "R": history[:, 2].copy(),
        }
