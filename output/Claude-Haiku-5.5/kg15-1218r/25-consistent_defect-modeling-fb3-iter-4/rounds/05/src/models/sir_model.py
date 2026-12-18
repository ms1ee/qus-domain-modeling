"""SIR (Susceptible-Infectious-Recovered) model with parameter validation."""
from __future__ import annotations

import logging
import math

import numpy as np

from .base import EpidemicModel, integrate_daily

logger = logging.getLogger(__name__)

SIR_DEFAULTS = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}

_NUMERIC_KEYS = ("N", "beta", "gamma", "S0", "I0", "R0", "days", "dt")
# Per-day rates above this value are outside the supported range.
MAX_RATE = 1.0


class ParameterValidator:
    """Detects anomalies in an SIR configuration.

    Each anomaly is returned as an (anomaly_type, error_message) tuple.
    Anomaly types: non_numeric, negative_value, out_of_range, abnormal_population,
    abnormal_initial_conditions, incorrect_time_parameter, invalid_time_step.
    """

    @staticmethod
    def check(config: dict) -> list[tuple[str, str]]:
        anomalies: list[tuple[str, str]] = []
        values: dict[str, float] = {}
        for key in _NUMERIC_KEYS:
            raw = config.get(key)
            try:
                val = float(raw)
            except (TypeError, ValueError):
                anomalies.append(("non_numeric", f"parameter '{key}' must be numeric, got {raw!r}"))
                continue
            if not math.isfinite(val):
                anomalies.append(("non_numeric", f"parameter '{key}' must be finite, got {raw!r}"))
                continue
            values[key] = val
        if anomalies:
            return anomalies

        for key in ("beta", "gamma"):
            if values[key] < 0:
                anomalies.append((
                    "negative_value",
                    f"rate '{key}' must be non-negative, got {values[key]}",
                ))
            elif values[key] > MAX_RATE:
                anomalies.append((
                    "out_of_range",
                    f"rate '{key}' must not exceed {MAX_RATE} per day, got {values[key]}",
                ))

        population = values["N"]
        if population <= 0:
            anomalies.append((
                "abnormal_population",
                f"total population N must be positive, got {population}",
            ))

        for key in ("S0", "I0", "R0"):
            if values[key] < 0:
                anomalies.append((
                    "abnormal_initial_conditions",
                    f"initial value {key} must be non-negative, got {values[key]}",
                ))
            elif population > 0 and values[key] > population:
                anomalies.append((
                    "out_of_range",
                    f"initial value {key}={values[key]} exceeds population N={population}",
                ))

        total = values["S0"] + values["I0"] + values["R0"]
        if population > 0 and abs(total - population) > 1e-6 * population:
            anomalies.append((
                "abnormal_initial_conditions",
                f"S0+I0+R0 = {total} must equal N = {population}",
            ))

        days = values["days"]
        if days < 1 or days != int(days):
            anomalies.append((
                "incorrect_time_parameter",
                f"simulation days must be a positive integer, got {days}",
            ))

        dt = values["dt"]
        if not 0 < dt <= 1:
            anomalies.append((
                "invalid_time_step",
                f"time step dt must satisfy 0 < dt <= 1, got {dt}",
            ))
        return anomalies


class SIRModel(EpidemicModel):
    """SIR model: dS = -beta*S*I/N, dI = beta*S*I/N - gamma*I, dR = gamma*I."""

    def __init__(self, config=None) -> None:
        cfg = dict(SIR_DEFAULTS)
        cfg.update(config or {})
        anomalies = ParameterValidator.check(cfg)
        if anomalies:
            raise ValueError("Invalid SIR parameters: " + "; ".join(msg for _, msg in anomalies))

        self.N = float(cfg["N"])
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.R0 = float(cfg["R0"])  # initial number of recovered individuals
        super().__init__("SIR", int(round(float(cfg["days"]))), float(cfg["dt"]))

        self.warnings: list[str] = []
        if self.gamma == 0:
            message = "gamma=0: recovery is disabled, the SIR model reduces to the SI model"
            self.warnings.append(message)
            logger.warning(message)
        # Division is guarded so that gamma=0 never raises ZeroDivisionError.
        self.basic_reproduction_number = self.beta / self.gamma if self.gamma > 0 else math.inf

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        s, i, _ = y
        infection = self.beta * s * i / self.N
        recovery = self.gamma * i
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self) -> dict:
        """Integrate the model; returns arrays S, I, R and time (one value per day)."""
        traj = integrate_daily(
            self._rhs, [self.S0, self.I0, self.R0], self.simulation_days, self.time_step
        )
        return {
            "time": np.arange(self.simulation_days + 1, dtype=float),
            "S": traj[:, 0],
            "I": traj[:, 1],
            "R": traj[:, 2],
        }
