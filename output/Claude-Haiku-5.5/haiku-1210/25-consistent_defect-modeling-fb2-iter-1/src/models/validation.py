"""Parameter validation and result consistency checks shared by all models."""
from __future__ import annotations

import math
import numbers
from dataclasses import dataclass
from typing import Iterable, List, Mapping

import numpy as np

# Allowed deviation (in people) when checking simulation output conservation.
COMPARTMENT_TOLERANCE = 1.0


@dataclass
class ValidationError:
    """A single detected parameter anomaly."""

    code: str
    message: str

    def __str__(self) -> str:
        return f"[{self.code}] {self.message}"


def _is_real(value) -> bool:
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _is_int(value) -> bool:
    return isinstance(value, numbers.Integral) and not isinstance(value, bool)


def _is_whole_days(value) -> bool:
    """Integers and integer-valued floats (e.g. 100.0 from JSON) are valid day counts."""
    if _is_int(value):
        return True
    return _is_real(value) and math.isfinite(value) and float(value).is_integer()


def _sum_tolerance(population: float) -> float:
    """Tight tolerance for the initial-condition sum check (only float round-off)."""
    return 1e-6 + 1e-9 * abs(population)


class ParameterValidator:
    """Detects anomalies in compartmental model configurations.

    Anomaly rules (nine codes):
        MISSING_PARAM, NON_FINITE, POP_NONPOSITIVE, NEG_RATE,
        TIME_DAYS_INVALID, TIME_STEP_RANGE, INIT_NEGATIVE,
        INIT_SUM_MISMATCH, INIT_EXCEEDS_POPULATION
    """

    anomaly_rule_count = 9

    def __init__(self) -> None:
        self.anomalyRuleCount = self.anomaly_rule_count

    def validate(self, config: Mapping, rate_keys: Iterable[str] = (),
                 compartment_keys: Iterable[str] = ()) -> List[ValidationError]:
        """Return every detected anomaly (an empty list means valid)."""
        rate_keys = tuple(rate_keys)
        compartment_keys = tuple(compartment_keys)
        errors: List[ValidationError] = []
        required = list(rate_keys) + list(compartment_keys) + ["N", "days", "dt"]

        missing = [key for key in required if key not in config]
        for key in missing:
            errors.append(ValidationError(
                "MISSING_PARAM", f"required parameter '{key}' is missing"))

        numeric_ok = True
        for key in required:
            if key in missing:
                numeric_ok = False
                continue
            value = config[key]
            if key == "days":
                if not _is_whole_days(value) or value <= 0:
                    errors.append(ValidationError(
                        "TIME_DAYS_INVALID",
                        f"days must be a positive integer, got {value!r}"))
                continue
            if not _is_real(value) or not math.isfinite(value):
                numeric_ok = False
                errors.append(ValidationError(
                    "NON_FINITE",
                    f"parameter '{key}' must be a finite number, got {value!r}"))
                continue
            if key == "N" and value <= 0:
                errors.append(ValidationError(
                    "POP_NONPOSITIVE",
                    f"total population N must be positive, got {value}"))
            if key in rate_keys and value < 0:
                errors.append(ValidationError(
                    "NEG_RATE",
                    f"parameter '{key}' must be non-negative, got {value}"))
            if key in compartment_keys and value < 0:
                errors.append(ValidationError(
                    "INIT_NEGATIVE",
                    f"initial condition '{key}' must be non-negative, got {value}"))
            if key == "dt" and not (0 < value <= 1):
                errors.append(ValidationError(
                    "TIME_STEP_RANGE",
                    f"time step dt must satisfy 0 < dt <= 1, got {value}"))

        if (numeric_ok and "N" not in missing and config["N"] > 0
                and all(key in config for key in compartment_keys)):
            total = float(sum(config[key] for key in compartment_keys))
            population = float(config["N"])
            if abs(total - population) > _sum_tolerance(population):
                if any(config[key] > population for key in compartment_keys):
                    errors.append(ValidationError(
                        "INIT_EXCEEDS_POPULATION",
                        f"initial compartments sum to {total:g}, exceeding N={population:g}"))
                else:
                    errors.append(ValidationError(
                        "INIT_SUM_MISMATCH",
                        f"initial compartments sum to {total:g} but N={population:g}"))
        return errors


def raise_if_invalid(errors: List[ValidationError]) -> None:
    """Raise ValueError listing all anomalies when any were detected."""
    if errors:
        raise ValueError("invalid parameters: " + "; ".join(str(e) for e in errors))


def check_result_consistency(arrays: Mapping, compartments: Iterable[str],
                             total_population: float,
                             tolerance: float = COMPARTMENT_TOLERANCE) -> List[str]:
    """Check simulation output for finiteness, negativity and population conservation."""
    issues: List[str] = []
    compartments = list(compartments)
    stack = np.vstack([np.asarray(arrays[c], dtype=float) for c in compartments])
    if not np.all(np.isfinite(stack)):
        issues.append("non-finite values detected in simulation output")
    if np.any(stack < -1e-9):
        issues.append("negative compartment values detected")
    total = stack.sum(axis=0)
    deviation = float(np.max(np.abs(total - total_population))) if total.size else 0.0
    if deviation > tolerance:
        issues.append(f"population not conserved: max deviation {deviation:.4g}")
    return issues
