"""Parameter validation rules for the epidemic and spatial models.

Detected anomaly types: missing or non-numeric values, negative values,
out-of-range parameters, abnormal initial conditions (compartments not
summing to N), incorrect time parameters and abnormal population sizes.
"""
from __future__ import annotations

import math
import numbers
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional

MAX_POPULATION = 1e10


@dataclass
class ValidationResult:
    """Outcome of a validation run."""

    is_valid: bool
    error_message: str = ""
    errors: List[str] = field(default_factory=list)


class ParameterValidator:
    """Applies validation rules to model configuration dictionaries."""

    def __init__(self) -> None:
        self.rules_applied = 0

    # ----- primitive rules -------------------------------------------------
    def _number(self, cfg: Dict[str, Any], key: str, errors: List[str]) -> Optional[float]:
        self.rules_applied += 1
        if key not in cfg or cfg[key] is None:
            errors.append(f"missing required parameter '{key}'")
            return None
        value = cfg[key]
        if (isinstance(value, bool) or not isinstance(value, numbers.Real)
                or not math.isfinite(float(value))):
            errors.append(f"parameter '{key}' must be a finite number, got {value!r}")
            return None
        return float(value)

    def _non_negative(self, key: str, value: Optional[float], errors: List[str]) -> None:
        self.rules_applied += 1
        if value is not None and value < 0:
            errors.append(f"negative value for '{key}': {value:g} (must be >= 0)")

    def _positive(self, key: str, value: Optional[float], errors: List[str]) -> None:
        self.rules_applied += 1
        if value is not None and value <= 0:
            errors.append(f"invalid value for '{key}': {value:g} (must be > 0)")

    def _upper(self, key: str, value: Optional[float], high: float, errors: List[str]) -> None:
        self.rules_applied += 1
        if value is not None and value > high:
            errors.append(f"out-of-range parameter '{key}': {value:g} exceeds upper bound {high:g}")

    def _population(self, n: Optional[float], errors: List[str]) -> None:
        self.rules_applied += 1
        if n is None:
            return
        if n <= 0:
            errors.append(f"abnormal population N={n:g}: must be positive")
        elif n > MAX_POPULATION:
            errors.append(f"abnormal population N={n:g}: exceeds limit {MAX_POPULATION:g}")

    def _initial(self, values: Dict[str, Optional[float]], n: Optional[float],
                 errors: List[str]) -> None:
        self.rules_applied += 1
        if n is None or any(v is None for v in values.values()):
            return
        total = sum(values.values())
        if not math.isclose(total, n, rel_tol=1e-9, abs_tol=1e-6):
            parts = " + ".join(f"{k}={v:g}" for k, v in values.items())
            errors.append(f"abnormal initial conditions: {parts} = {total:g}, must equal N={n:g}")

    def _time(self, days: Optional[float], dt: Optional[float], errors: List[str]) -> None:
        self.rules_applied += 1
        if days is not None and (days <= 0 or not float(days).is_integer()):
            errors.append(f"incorrect time parameter 'days': {days:g} (must be a positive integer)")
        self.rules_applied += 1
        if dt is not None and not (0.0 < dt <= 1.0):
            errors.append(f"incorrect time parameter 'dt': {dt:g} (must satisfy 0 < dt <= 1 day)")

    def _finish(self, errors: List[str]) -> ValidationResult:
        return ValidationResult(is_valid=not errors,
                                error_message="; ".join(errors),
                                errors=list(errors))

    # ----- generic entry point ---------------------------------------------
    def validate(self, cfg: Dict[str, Any], required: Iterable[str],
                 nonnegative: Iterable[str] = (), positive: Iterable[str] = (),
                 upper: Optional[Dict[str, float]] = None,
                 initial: Iterable[str] = (), time: bool = True) -> ValidationResult:
        """Validate a configuration against a list of rules."""
        errors: List[str] = []
        values: Dict[str, Optional[float]] = {}
        for key in required:
            values[key] = self._number(cfg, key, errors)
        for key in nonnegative:
            self._non_negative(key, values.get(key), errors)
        for key in positive:
            self._positive(key, values.get(key), errors)
        for key, high in (upper or {}).items():
            self._upper(key, values.get(key), high, errors)
        if "N" in values:
            self._population(values["N"], errors)
        initial = list(initial)
        if initial:
            self._initial({k: values.get(k) for k in initial}, values.get("N"), errors)
        if time:
            self._time(values.get("days"), values.get("dt"), errors)
        return self._finish(errors)

    # ----- model-specific rule sets ----------------------------------------
    def validate_si(self, cfg: Dict[str, Any]) -> ValidationResult:
        return self.validate(
            cfg,
            required=("N", "beta", "r", "S0", "I0", "days", "dt"),
            nonnegative=("beta", "r", "S0", "I0"),
            initial=("S0", "I0"),
        )

    def validate_sir(self, cfg: Dict[str, Any]) -> ValidationResult:
        return self.validate(
            cfg,
            required=("N", "beta", "gamma", "S0", "I0", "R0", "days", "dt"),
            nonnegative=("beta", "gamma", "S0", "I0", "R0"),
            upper={"beta": 1.0, "gamma": 1.0},
            initial=("S0", "I0", "R0"),
        )

    def validate_seir(self, cfg: Dict[str, Any]) -> ValidationResult:
        return self.validate(
            cfg,
            required=("N", "beta", "sigma", "gamma", "r", "S0", "E0", "I0", "R0", "days", "dt"),
            nonnegative=("beta", "gamma", "r", "S0", "E0", "I0", "R0"),
            positive=("sigma",),
            upper={"beta": 1.0, "sigma": 1.0, "gamma": 1.0},
            initial=("S0", "E0", "I0", "R0"),
        )

    def validate_isolation(self, cfg: Dict[str, Any]) -> ValidationResult:
        states = ("S0", "E0", "I0", "R0", "Sq0", "Eq0", "H0")
        rates = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")
        return self.validate(
            cfg,
            required=("N",) + rates + states + ("days", "dt"),
            nonnegative=rates + states,
            upper={"beta": 1.0},
            initial=states,
        )

    def validate_spatial(self, cfg: Dict[str, Any]) -> ValidationResult:
        return self.validate(
            cfg,
            required=("grid_size", "num_individuals", "sigma", "beta", "sigma_rate", "gamma",
                      "v1", "v2", "isolation_duration", "days", "dt", "initial_infected",
                      "distance_threshold"),
            nonnegative=("sigma", "beta", "sigma_rate", "gamma", "v1", "v2", "initial_infected"),
            positive=("grid_size", "num_individuals", "isolation_duration", "distance_threshold"),
            upper={"beta": 1.0, "v1": 1.0, "v2": 1.0, "gamma": 1.0, "sigma_rate": 1.0},
        )
