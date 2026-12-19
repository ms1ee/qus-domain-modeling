"""Parameter validation and result consistency checks shared by all models."""

from __future__ import annotations

import math
import numbers
from dataclasses import dataclass
from typing import Any, Dict, List

import numpy as np

KNOWN_MODELS = ("SI", "SIR", "SEIR", "ISOLATION", "SPATIAL")
COMPARTMENTS = ("S", "E", "I", "R", "Sq", "Eq", "H")


@dataclass
class ValidationError:
    """One parameter problem. severity is 'error' (fatal) or 'warning'."""

    parameter_name: str
    message: str
    severity: str = "error"

    def __str__(self) -> str:
        return f"[{self.severity.upper()}] {self.parameter_name}: {self.message}"


def is_finite_number(value: Any) -> bool:
    """Return True for finite real numbers (bool and None are rejected)."""
    return (isinstance(value, numbers.Real)
            and not isinstance(value, bool)
            and math.isfinite(float(value)))


class ParameterValidator:
    """Detects parameter anomalies and reports them with specific messages.

    Anomaly types covered: non-numeric/missing values, abnormal population,
    negative values, abnormal initial conditions, incorrect time parameters,
    out-of-range parameters, and zero recovery rate (valid, but reported).
    """

    def __init__(self) -> None:
        self.rules_applied: List[str] = []

    # ------------------------------------------------------------------ API
    def validate(self, model_type: str, config: Dict[str, Any]) -> List[ValidationError]:
        """Validate ``config`` for ``model_type`` and return all findings."""
        if model_type not in KNOWN_MODELS:
            raise ValueError(f"unknown model type '{model_type}'")
        if not isinstance(config, dict):
            return [ValidationError("config", "configuration must be a dictionary")]
        checks = {
            "SI": self._check_si,
            "SIR": self._check_sir,
            "SEIR": self._check_seir,
            "ISOLATION": self._check_isolation,
            "SPATIAL": self._check_spatial,
        }
        errors: List[ValidationError] = []
        checks[model_type](config, errors)
        return errors

    @staticmethod
    def raise_for_errors(errors: List[ValidationError]) -> None:
        """Raise ValueError listing every fatal (severity 'error') problem."""
        fatal = [str(e) for e in errors if e.severity == "error"]
        if fatal:
            raise ValueError("Invalid parameters: " + "; ".join(fatal))

    # ---------------------------------------------------------- rule blocks
    def _mark(self, rule: str) -> None:
        if rule not in self.rules_applied:
            self.rules_applied.append(rule)

    def _numeric(self, cfg: Dict[str, Any], keys, errors: List[ValidationError]) -> bool:
        """Every listed key must exist and be a finite number."""
        self._mark("finite_numeric")
        ok = True
        for key in keys:
            if key not in cfg:
                errors.append(ValidationError(key, "parameter is missing"))
                ok = False
            elif not is_finite_number(cfg[key]):
                errors.append(ValidationError(
                    key, f"must be a finite number, got {cfg[key]!r}"))
                ok = False
        return ok

    def _population(self, cfg, errors) -> None:
        self._mark("population_value")
        n = cfg["N"]
        if n <= 0:
            errors.append(ValidationError(
                "N", f"abnormal population value {n}: total population must be positive"))
        elif n > 1e10:
            errors.append(ValidationError(
                "N", f"population {n} is unrealistically large", "warning"))

    def _non_negative(self, cfg, keys, errors, what: str) -> None:
        self._mark("negative_value")
        for key in keys:
            if cfg[key] < 0:
                errors.append(ValidationError(
                    key, f"negative value {cfg[key]} is not allowed ({what} must be >= 0)"))

    def _initial(self, cfg, keys, errors) -> None:
        self._mark("initial_condition")
        for key in keys:
            if cfg[key] < 0:
                errors.append(ValidationError(
                    key, f"abnormal initial condition: {key}={cfg[key]} is negative"))
        total = sum(cfg[k] for k in keys)
        n = cfg["N"]
        if abs(total - n) > 1e-6 * max(1.0, abs(n)):
            errors.append(ValidationError(
                "+".join(keys),
                f"abnormal initial condition: initial values sum to {total} "
                f"but population N={n}"))

    def _time(self, cfg, errors) -> None:
        self._mark("time_parameter")
        days, dt = cfg["days"], cfg["dt"]
        if days <= 0 or float(days) != int(days):
            errors.append(ValidationError(
                "days", f"incorrect time parameter: days must be a positive integer, got {days}"))
        if dt <= 0:
            errors.append(ValidationError(
                "dt", f"incorrect time parameter: time step must be positive, got {dt}"))
        elif dt > 1:
            errors.append(ValidationError(
                "dt", f"incorrect time parameter: time step {dt} exceeds 1 day"))

    def _out_of_range(self, cfg, limits: Dict[str, float], errors) -> None:
        self._mark("out_of_range")
        for key, upper in limits.items():
            if key in cfg and cfg[key] > upper:
                errors.append(ValidationError(
                    key, f"out-of-range value {cfg[key]} exceeds plausible limit {upper}",
                    "warning"))

    def _zero_recovery(self, gamma, errors) -> None:
        self._mark("zero_recovery_rate")
        if gamma == 0:
            errors.append(ValidationError(
                "gamma", "gamma=0 disables recovery: the model reduces to the SI model "
                         "and R0 is infinite", "warning"))

    # ---------------------------------------------------------- model checks
    def _check_si(self, cfg, errors) -> None:
        keys = ["N", "beta", "r", "S0", "I0", "days", "dt"]
        if not self._numeric(cfg, keys, errors):
            return
        self._population(cfg, errors)
        self._non_negative(cfg, ["beta", "r"], errors, "rate")
        self._initial(cfg, ["S0", "I0"], errors)
        self._time(cfg, errors)
        self._out_of_range(cfg, {"beta": 10.0, "r": 1000.0}, errors)

    def _check_sir(self, cfg, errors) -> None:
        keys = ["N", "beta", "gamma", "S0", "I0", "R0", "days", "dt"]
        if not self._numeric(cfg, keys, errors):
            return
        self._population(cfg, errors)
        self._non_negative(cfg, ["beta", "gamma"], errors, "rate")
        self._initial(cfg, ["S0", "I0", "R0"], errors)
        self._time(cfg, errors)
        self._out_of_range(cfg, {"beta": 10.0, "gamma": 10.0}, errors)
        self._zero_recovery(cfg["gamma"], errors)

    def _check_seir(self, cfg, errors) -> None:
        keys = ["N", "beta", "sigma", "gamma", "r", "S0", "E0", "I0", "R0", "days", "dt"]
        if not self._numeric(cfg, keys, errors):
            return
        self._population(cfg, errors)
        self._non_negative(cfg, ["beta", "sigma", "gamma", "r"], errors, "rate")
        self._initial(cfg, ["S0", "E0", "I0", "R0"], errors)
        self._time(cfg, errors)
        self._out_of_range(cfg, {"beta": 10.0, "sigma": 10.0, "gamma": 10.0}, errors)
        self._mark("boolean_flag")
        if not isinstance(cfg.get("infectious_in_latent", False), bool):
            errors.append(ValidationError("infectious_in_latent", "must be True or False"))
        self._zero_recovery(cfg["gamma"], errors)

    def _check_isolation(self, cfg, errors) -> None:
        rates = ["beta", "sigma", "gamma", "q", "deltaI", "gammaI",
                 "lambda_val", "deltaH", "alpha"]
        states = ["S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0"]
        if not self._numeric(cfg, ["N"] + rates + states + ["days", "dt"], errors):
            return
        self._population(cfg, errors)
        self._non_negative(cfg, rates, errors, "rate")
        self._initial(cfg, states, errors)
        self._time(cfg, errors)
        self._out_of_range(cfg, {"beta": 10.0, "q": 1.0, "deltaI": 1.0}, errors)
        self._zero_recovery(cfg["gamma"], errors)

    def _check_spatial(self, cfg, errors) -> None:
        keys = ["grid_size", "num_individuals", "sigma", "beta", "sigma_rate", "gamma",
                "v1", "v2", "isolation_duration", "days", "dt", "initial_infected"]
        if not self._numeric(cfg, keys, errors):
            return
        self._mark("spatial_geometry")
        if cfg["grid_size"] <= 0:
            errors.append(ValidationError("grid_size", "abnormal grid size: must be positive"))
        if cfg["num_individuals"] <= 0:
            errors.append(ValidationError(
                "num_individuals", "abnormal population value: must be positive"))
        if not 0 <= cfg["initial_infected"] <= cfg["num_individuals"]:
            errors.append(ValidationError(
                "initial_infected", "abnormal initial condition: outside [0, num_individuals]"))
        threshold = cfg.get("distance_threshold", 4.0)
        if not is_finite_number(threshold) or threshold <= 0:
            errors.append(ValidationError(
                "distance_threshold", f"must be a positive number, got {threshold!r}"))
        self._non_negative(cfg, ["sigma", "beta", "sigma_rate", "gamma", "v1", "v2",
                                 "isolation_duration"], errors, "rate or intensity")
        self._out_of_range(cfg, {"beta": 1.0, "v1": 1.0, "v2": 1.0}, errors)
        self._time(cfg, errors)


def check_result_consistency(result: Dict[str, Any], population: float,
                             tolerance: float = 1e-6) -> List[str]:
    """Check that compartments sum to the population and are non-negative.

    Returns a list of human-readable problems (empty when consistent).
    """
    messages: List[str] = []
    arrays = {k: np.asarray(result[k], dtype=float)
              for k in COMPARTMENTS if k in result}
    if not arrays:
        return ["no compartment series found in result"]
    total = np.sum(list(arrays.values()), axis=0)
    scale = max(1.0, abs(float(population)))
    deviation = float(np.max(np.abs(total - population)))
    if deviation > tolerance * scale:
        messages.append(f"compartments do not sum to N: max deviation {deviation:.3g}")
    for name, values in arrays.items():
        if not np.all(np.isfinite(values)):
            messages.append(f"{name} contains non-finite values")
        elif values.min() < -tolerance * scale:
            messages.append(f"{name} has negative values (min {values.min():.3g})")
    return messages
