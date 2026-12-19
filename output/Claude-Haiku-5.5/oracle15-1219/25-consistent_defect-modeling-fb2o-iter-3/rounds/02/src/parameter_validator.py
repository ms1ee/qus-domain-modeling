"""Parameter validation for all epidemic models.

Each check produces :class:`ValidationError` records carrying an anomaly
type and a specific message. :func:`validate_or_raise` turns the collected
records into a single ``ValueError`` for model constructors.
"""

from __future__ import annotations

import math
import numbers
from dataclasses import dataclass
from typing import Dict, List

ANOMALY_NEGATIVE = "negative_value"
ANOMALY_OUT_OF_RANGE = "out_of_range"
ANOMALY_INITIAL = "abnormal_initial_condition"
ANOMALY_TIME = "incorrect_time_parameter"
ANOMALY_POPULATION = "abnormal_population"
ANOMALY_NON_FINITE = "non_finite_value"
ANOMALY_TYPE = "invalid_type"


@dataclass(frozen=True)
class ValidationError:
    """One detected parameter anomaly."""

    anomaly_type: str
    message: str

    def __str__(self) -> str:
        return f"[{self.anomaly_type}] {self.message}"


def _number(config: Dict, key: str, errors: List[ValidationError]):
    """Return config[key] as a finite float, or record an error and return None."""
    if key not in config:
        return None
    value = config[key]
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        errors.append(
            ValidationError(ANOMALY_TYPE, f"parameter '{key}' must be numeric, got {value!r}")
        )
        return None
    value = float(value)
    if not math.isfinite(value):
        errors.append(
            ValidationError(ANOMALY_NON_FINITE, f"parameter '{key}' must be finite, got {value}")
        )
        return None
    return value


def _nonnegative(config, key, errors, upper=None):
    """Check that a rate-like parameter is non-negative (and optionally <= upper)."""
    value = _number(config, key, errors)
    if value is None:
        return None
    if value < 0:
        errors.append(
            ValidationError(ANOMALY_NEGATIVE, f"parameter '{key}' must be non-negative, got {value}")
        )
    elif upper is not None and value > upper:
        errors.append(
            ValidationError(ANOMALY_OUT_OF_RANGE, f"parameter '{key}' must be <= {upper}, got {value}")
        )
    return value


def _positive_recovery_rate(config, key, errors, upper=None):
    """Check that a recovery rate is strictly positive (and optionally <= upper).

    gamma = 0 means no recovery; the SIR model cannot represent it (the SI
    model must be used instead), so it is rejected with a clear message.
    """
    value = _number(config, key, errors)
    if value is None:
        return None
    if value < 0:
        errors.append(
            ValidationError(ANOMALY_NEGATIVE, f"parameter '{key}' must be non-negative, got {value}")
        )
    elif value == 0:
        errors.append(
            ValidationError(
                ANOMALY_OUT_OF_RANGE,
                f"parameter '{key}' must be > 0 for the SIR model (gamma = 0 means no "
                f"recovery; use the SI model for that case)",
            )
        )
    elif upper is not None and value > upper:
        errors.append(
            ValidationError(ANOMALY_OUT_OF_RANGE, f"parameter '{key}' must be <= {upper}, got {value}")
        )
    return value


def _check_population(config, errors):
    """Check that the total population N is a positive integer."""
    value = _number(config, "N", errors)
    if value is None:
        return None
    if value <= 0 or value != int(value):
        errors.append(
            ValidationError(
                ANOMALY_POPULATION,
                f"population N must be a positive integer, got {value}",
            )
        )
        return None
    return value


def _check_time(config, errors):
    """Check the simulation horizon (positive integer days) and time step (0 < dt <= 1)."""
    days = _number(config, "days", errors)
    if days is not None and (days <= 0 or days != int(days)):
        errors.append(
            ValidationError(
                ANOMALY_TIME,
                f"simulation days must be a positive integer, got {days}",
            )
        )
    dt = _number(config, "dt", errors)
    if dt is not None and not 0.0 < dt <= 1.0:
        errors.append(
            ValidationError(
                ANOMALY_TIME,
                f"time step dt must satisfy 0 < dt <= 1 day, got {dt}",
            )
        )


def _check_initial(config, keys, population, errors):
    """Check non-negativity of initial counts and that they sum to N."""
    values = {}
    complete = True
    for key in keys:
        value = _number(config, key, errors)
        if value is None:
            complete = False
            continue
        if value < 0:
            errors.append(
                ValidationError(
                    ANOMALY_INITIAL,
                    f"initial count '{key}' must be non-negative, got {value}",
                )
            )
            complete = False
        values[key] = value
    if complete and population is not None and len(values) == len(keys):
        total = sum(values.values())
        if abs(total - population) > 0.5:
            errors.append(
                ValidationError(
                    ANOMALY_INITIAL,
                    f"initial compartments {' + '.join(keys)} sum to {total:g}, "
                    f"but population N = {population:g}",
                )
            )


def _rules_si(cfg, errors):
    population = _check_population(cfg, errors)
    _check_time(cfg, errors)
    _nonnegative(cfg, "beta", errors)
    _nonnegative(cfg, "r", errors)
    _check_initial(cfg, ("S0", "I0"), population, errors)


def _rules_sir(cfg, errors):
    population = _check_population(cfg, errors)
    _check_time(cfg, errors)
    _nonnegative(cfg, "beta", errors)
    # gamma must be strictly positive: gamma = 0 is rejected with a clear message.
    _positive_recovery_rate(cfg, "gamma", errors, upper=1.0)
    _check_initial(cfg, ("S0", "I0", "R0"), population, errors)


def _rules_seir(cfg, errors):
    population = _check_population(cfg, errors)
    _check_time(cfg, errors)
    _nonnegative(cfg, "beta", errors)
    _nonnegative(cfg, "sigma", errors)
    _nonnegative(cfg, "gamma", errors, upper=1.0)
    _nonnegative(cfg, "r", errors)
    _nonnegative(cfg, "latent_infectivity", errors, upper=1.0)
    _check_initial(cfg, ("S0", "E0", "I0", "R0"), population, errors)


def _rules_isolation(cfg, errors):
    population = _check_population(cfg, errors)
    _check_time(cfg, errors)
    for key in ("beta", "sigma", "lambda_val", "deltaH", "alpha", "deltaI", "gammaI"):
        _nonnegative(cfg, key, errors)
    _nonnegative(cfg, "gamma", errors, upper=1.0)
    _nonnegative(cfg, "q", errors, upper=1.0)
    _check_initial(
        cfg,
        ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0"),
        population,
        errors,
    )


def _rules_spatial(cfg, errors):
    grid = _number(cfg, "grid_size", errors)
    if grid is not None and (grid <= 0 or grid != int(grid)):
        errors.append(
            ValidationError(
                ANOMALY_OUT_OF_RANGE,
                f"grid_size must be a positive integer, got {grid}",
            )
        )
    num = _number(cfg, "num_individuals", errors)
    if num is not None and (num <= 0 or num != int(num)):
        errors.append(
            ValidationError(
                ANOMALY_POPULATION,
                f"num_individuals must be a positive integer, got {num}",
            )
        )
    infected = _number(cfg, "initial_infected", errors)
    if infected is not None and num is not None:
        if infected < 0 or infected > num or infected != int(infected):
            errors.append(
                ValidationError(
                    ANOMALY_INITIAL,
                    f"initial_infected must be an integer in [0, {num:g}], got {infected}",
                )
            )
    _nonnegative(cfg, "sigma", errors)
    _nonnegative(cfg, "beta", errors, upper=1.0)
    _nonnegative(cfg, "sigma_rate", errors)
    _nonnegative(cfg, "gamma", errors, upper=1.0)
    _nonnegative(cfg, "v1", errors, upper=1.0)
    _nonnegative(cfg, "v2", errors, upper=1.0)
    duration = _number(cfg, "isolation_duration", errors)
    if duration is not None and duration <= 0:
        errors.append(
            ValidationError(
                ANOMALY_OUT_OF_RANGE,
                f"isolation_duration must be positive, got {duration}",
            )
        )
    threshold = _number(cfg, "transmission_distance_threshold", errors)
    if threshold is not None and threshold <= 0:
        errors.append(
            ValidationError(
                ANOMALY_OUT_OF_RANGE,
                f"transmission_distance_threshold must be positive, got {threshold}",
            )
        )
    _check_time(cfg, errors)


_RULES = {
    "SI": _rules_si,
    "SIR": _rules_sir,
    "SEIR": _rules_seir,
    "ISOLATION": _rules_isolation,
    "SPATIAL": _rules_spatial,
}


class ParameterValidator:
    """Validate model configurations and report anomalies."""

    validator_name = "ParameterValidator"

    def validate(self, model_type: str, config: Dict) -> List[ValidationError]:
        """Return all detected anomalies for the given model type."""
        rule = _RULES.get(str(model_type).upper())
        if rule is None:
            raise ValueError(f"unknown model type '{model_type}'")
        errors: List[ValidationError] = []
        rule(dict(config), errors)
        return errors

    @staticmethod
    def raise_if_invalid(errors: List[ValidationError]) -> None:
        """Raise ValueError listing every anomaly if the list is not empty."""
        if errors:
            raise ValueError("; ".join(err.message for err in errors))


def validate_or_raise(model_type: str, config: Dict) -> None:
    """Validate a configuration and raise ValueError with specific messages."""
    ParameterValidator.raise_if_invalid(ParameterValidator().validate(model_type, config))
