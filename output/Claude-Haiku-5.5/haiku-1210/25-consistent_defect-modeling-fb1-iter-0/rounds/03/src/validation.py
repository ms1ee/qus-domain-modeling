"""Parameter validation shared by the epidemic models.

Every check produces a ValidationError with a machine-readable error code and a
human-readable message. Models raise ValueError containing all messages.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Sequence

import numpy as np

BETA_UPPER_BOUND = 10.0
GAMMA_UPPER_BOUND = 1.0


@dataclass(frozen=True)
class ValidationError:
    """A single parameter anomaly detected by a validation rule."""

    error_code: str
    message: str

    def __str__(self) -> str:
        return f"[{self.error_code}] {self.message}"


def is_number(value: Any) -> bool:
    """Return True for finite, non-boolean real numbers."""
    if isinstance(value, (bool, np.bool_)):
        return False
    if not isinstance(value, (int, float, np.integer, np.floating)):
        return False
    return bool(np.isfinite(value))


def is_whole(value: Any) -> bool:
    """Return True if value is a finite number with an integral value."""
    return is_number(value) and float(value).is_integer()


def fill_susceptible(config: Dict[str, Any], other_keys: Sequence[str],
                     population_key: str = "N", susceptible_key: str = "S0") -> Dict[str, Any]:
    """Derive S0 = N - sum(other compartments) when S0 is not provided (None)."""
    keys = (population_key,) + tuple(other_keys)
    if config.get(susceptible_key) is None and all(is_number(config.get(k)) for k in keys):
        config[susceptible_key] = config[population_key] - sum(config[k] for k in other_keys)
    return config


def validate_model_config(config: Dict[str, Any], rate_keys: Iterable[str] = (),
                          compartment_keys: Iterable[str] = (),
                          population_key: str = "N") -> List[ValidationError]:
    """Run generic checks: population, rates, compartments, sums, time parameters."""
    errors: List[ValidationError] = []
    rate_keys = tuple(rate_keys)
    compartment_keys = tuple(compartment_keys)

    population = config.get(population_key)
    population_ok = False
    if not is_number(population):
        errors.append(ValidationError(
            "E_POPULATION_TYPE",
            f"total population {population_key} must be a finite number, got {population!r}"))
    elif population <= 0 or not float(population).is_integer():
        errors.append(ValidationError(
            "E_POPULATION_VALUE",
            f"total population {population_key} must be a positive integer, got {population}"))
    else:
        population_ok = True

    for key in rate_keys:
        value = config.get(key)
        if not is_number(value):
            errors.append(ValidationError(
                "E_PARAMETER_TYPE", f"parameter {key} must be a finite number, got {value!r}"))
        elif value < 0:
            errors.append(ValidationError(
                "E_NEGATIVE_PARAMETER", f"parameter {key} must be non-negative, got {value}"))

    values: Dict[str, float] = {}
    for key in compartment_keys:
        value = config.get(key)
        if not is_number(value):
            errors.append(ValidationError(
                "E_INITIAL_CONDITION",
                f"initial condition {key} must be a finite number, got {value!r}"))
        elif value < 0:
            errors.append(ValidationError(
                "E_INITIAL_CONDITION",
                f"initial condition {key} must be non-negative, got {value}"))
        else:
            values[key] = float(value)

    if compartment_keys and population_ok and len(values) == len(compartment_keys):
        total = sum(values.values())
        if abs(total - float(population)) > 1e-6:
            errors.append(ValidationError(
                "E_INITIAL_CONDITION",
                f"{' + '.join(compartment_keys)} = {total:g} must equal "
                f"{population_key} = {int(population)}"))

    days = config.get("days")
    if not is_whole(days) or days <= 0:
        errors.append(ValidationError(
            "E_TIME_PARAMETER", f"days must be a positive integer, got {days!r}"))
    dt = config.get("dt")
    if not is_number(dt) or not 0 < dt <= 1:
        errors.append(ValidationError(
            "E_TIME_PARAMETER", f"time step dt must satisfy 0 < dt <= 1, got {dt!r}"))
    return errors


def validate_sir_config(config: Dict[str, Any]) -> List[ValidationError]:
    """Validate SIR parameters, adding range checks for beta and gamma."""
    errors = validate_model_config(config, rate_keys=("beta", "gamma"),
                                   compartment_keys=("S0", "I0", "R0"))
    beta = config.get("beta")
    gamma = config.get("gamma")
    if is_number(beta) and beta > BETA_UPPER_BOUND:
        errors.append(ValidationError(
            "E_OUT_OF_RANGE", f"transmission rate beta must not exceed {BETA_UPPER_BOUND}, got {beta}"))
    if is_number(gamma) and gamma > GAMMA_UPPER_BOUND:
        errors.append(ValidationError(
            "E_OUT_OF_RANGE", f"recovery rate gamma must not exceed {GAMMA_UPPER_BOUND}, got {gamma}"))
    return errors


def raise_if_invalid(errors: Sequence[ValidationError]) -> None:
    """Raise ValueError listing all validation errors, if any."""
    if errors:
        raise ValueError("Invalid model parameters: " + "; ".join(str(e) for e in errors))
