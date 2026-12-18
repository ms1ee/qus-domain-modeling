"""Parameter anomaly detection for the SIR model (PRD 2.1 validation mechanism)."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Dict, List, Optional

# Plausible ranges for rate parameters (per day).
SIR_PARAMETER_RANGES: Dict[str, tuple] = {"beta": (0.0, 10.0), "gamma": (0.0, 10.0)}
CONSISTENCY_TOLERANCE = 1e-6
REQUIRED_KEYS = ("N", "beta", "gamma", "S0", "I0", "R0", "days", "dt")


def _numeric(name: str, value, errors: List[str]) -> Optional[float]:
    """Convert a config value to float, recording an error when that is impossible."""
    if isinstance(value, bool):
        errors.append(f"[NON_NUMERIC] {name} must be a number, got boolean {value!r}")
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        errors.append(f"[NON_NUMERIC] {name} must be a number, got {value!r}")
        return None
    if not math.isfinite(number):
        errors.append(f"[NON_FINITE] {name} must be finite, got {value!r}")
        return None
    return number


def validate_sir_config(cfg: Mapping) -> List[str]:
    """Return a list of descriptive anomaly messages (empty when the parameters are valid).

    Detected anomaly categories:
      * MISSING_PARAMETER / NON_NUMERIC / NON_FINITE
      * ABNORMAL_POPULATION: N must be positive
      * NEGATIVE_PARAMETER: beta or gamma is negative (must be non-negative)
      * OUT_OF_RANGE: beta or gamma is out of range (above the plausible maximum)
      * ABNORMAL_INITIAL_CONDITION: negative S0/I0/R0, or S0+I0+R0 differs from N
      * INVALID_TIME_PARAMETER: days is not a positive integer, or dt is outside (0, 1]
    """
    errors: List[str] = []
    values: Dict[str, Optional[float]] = {}
    for name in REQUIRED_KEYS:
        if name not in cfg:
            errors.append(f"[MISSING_PARAMETER] required parameter {name} is missing")
            continue
        values[name] = _numeric(name, cfg[name], errors)

    population = values.get("N")
    if population is not None and population <= 0:
        errors.append(
            f"[ABNORMAL_POPULATION] abnormal population: N must be positive, got N={population}"
        )

    for name in ("beta", "gamma"):
        value = values.get(name)
        if value is None:
            continue
        low, high = SIR_PARAMETER_RANGES[name]
        if value < 0:
            errors.append(
                f"[NEGATIVE_PARAMETER] negative value: {name} must be non-negative "
                f"(got {name}={value})"
            )
        elif value > high:
            errors.append(
                f"[OUT_OF_RANGE] {name}={value} is out of range; "
                f"expected a value within [{low}, {high}]"
            )

    for name in ("S0", "I0", "R0"):
        value = values.get(name)
        if value is not None and value < 0:
            errors.append(
                f"[ABNORMAL_INITIAL_CONDITION] abnormal initial condition: {name} must be "
                f"non-negative, got {name}={value}"
            )

    needed = ("N", "S0", "I0", "R0")
    if all(values.get(key) is not None for key in needed):
        total = values["S0"] + values["I0"] + values["R0"]
        if abs(total - values["N"]) > CONSISTENCY_TOLERANCE * max(1.0, values["N"]):
            errors.append(
                f"[ABNORMAL_INITIAL_CONDITION] abnormal initial condition: S0+I0+R0={total} "
                f"must equal N={values['N']}"
            )

    days = values.get("days")
    if days is not None and (days <= 0 or not days.is_integer()):
        errors.append(
            f"[INVALID_TIME_PARAMETER] invalid time parameter: days must be a positive "
            f"integer, got days={days}"
        )

    dt = values.get("dt")
    if dt is not None and not 0.0 < dt <= 1.0:
        errors.append(
            f"[INVALID_TIME_PARAMETER] invalid time parameter: dt must be in (0, 1], got dt={dt}"
        )

    return errors


def sir_warnings(cfg: Mapping) -> List[str]:
    """Return non-fatal warnings for edge cases that are still valid inputs."""
    warnings: List[str] = []
    gamma = cfg.get("gamma")
    try:
        if gamma is not None and float(gamma) == 0.0:
            warnings.append(
                "gamma=0: no recovery, the SIR model reduces to the SI model and R0 is infinite"
            )
    except (TypeError, ValueError):
        pass
    return warnings
