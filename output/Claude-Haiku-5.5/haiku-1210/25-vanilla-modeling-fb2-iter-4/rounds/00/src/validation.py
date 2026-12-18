"""Parameter validation shared by all epidemic models."""

import math
from dataclasses import dataclass

import numpy as np

# Error codes for the different anomaly categories.
ERROR_NEGATIVE = "E001_NEGATIVE_VALUE"
ERROR_NON_FINITE = "E002_NON_FINITE_VALUE"
ERROR_OUT_OF_RANGE = "E003_OUT_OF_RANGE"
ERROR_INITIAL = "E004_ABNORMAL_INITIAL_CONDITION"
ERROR_TIME = "E005_INCORRECT_TIME_PARAMETER"
ERROR_POPULATION = "E006_ABNORMAL_POPULATION"
ERROR_DIVISION = "E007_DIVISION_BY_ZERO"

# Upper bounds for per-day rates and for contact rates.
MAX_RATE = 10.0
MAX_CONTACT_RATE = 1000.0


@dataclass
class ValidationError:
    """A single detected parameter anomaly."""

    error_code: str
    parameter_name: str
    message: str


def is_number(value):
    """True for real numeric scalars (booleans excluded)."""
    return isinstance(value, (int, float, np.integer, np.floating)) and not isinstance(
        value, (bool, np.bool_)
    )


def is_finite_number(value):
    """True for finite real numeric scalars."""
    return is_number(value) and math.isfinite(float(value))


def is_integer_value(value):
    """True for finite numbers with an integral value."""
    return is_finite_number(value) and float(value).is_integer()


def build_config(defaults, user_config=None, compartments=(), susceptible_key="S0"):
    """Merge user overrides into defaults.

    When the susceptible count is not given explicitly it is set to
    N minus the sum of the other compartments, so that the population is conserved.
    """
    cfg = dict(defaults)
    user = dict(user_config or {})
    cfg.update(user)
    if (
        susceptible_key not in user
        and is_finite_number(cfg.get("N"))
        and all(is_finite_number(cfg.get(key)) for key in compartments)
    ):
        cfg[susceptible_key] = cfg["N"] - sum(cfg[key] for key in compartments)
    return cfg


def _check_bounded(config, key, add, upper):
    """Check that a parameter is a finite, non-negative (and optionally bounded) number."""
    value = config.get(key)
    if not is_finite_number(value):
        add(ERROR_NON_FINITE, key, f"{key} must be a finite real number, got {value!r}")
    elif value < 0:
        add(ERROR_NEGATIVE, key, f"{key} must be non-negative, got {value}")
    elif upper is not None and value > upper:
        add(ERROR_OUT_OF_RANGE, key, f"{key}={value} is out of range [0, {upper}]")


class ParameterValidator:
    """Detects parameter anomalies and raises ValueError with specific messages.

    Anomaly categories: negative values, non-finite values, out-of-range parameters,
    abnormal initial conditions, incorrect time parameters, abnormal population
    values and division-by-zero risks (gamma = 0).
    """

    minimum_anomaly_types = 5

    def __init__(self, validation_enabled=True):
        self.validation_enabled = validation_enabled
        self.last_errors = []

    def collect_errors(
        self,
        config,
        rate_keys=(),
        contact_keys=(),
        nonnegative_keys=(),
        positive_keys=(),
        initial_keys=(),
        population_key="N",
    ):
        """Return the list of ValidationError objects found in config."""
        errors = []

        def add(code, name, message):
            errors.append(ValidationError(code, name, message))

        # Population
        population = config.get(population_key)
        population_ok = is_integer_value(population) and population > 0
        if not population_ok:
            add(
                ERROR_POPULATION,
                population_key,
                f"population {population_key} must be a positive integer, got {population!r}",
            )

        # Rates and other parameters
        for key in rate_keys:
            _check_bounded(config, key, add, MAX_RATE)
        for key in contact_keys:
            _check_bounded(config, key, add, MAX_CONTACT_RATE)
        for key in nonnegative_keys:
            _check_bounded(config, key, add, None)
        for key in positive_keys:
            value = config.get(key)
            if is_finite_number(value) and float(value) == 0.0:
                add(
                    ERROR_DIVISION,
                    key,
                    f"{key}=0 causes division by zero (R0 = beta/gamma); {key} must be greater than 0",
                )

        # Initial conditions
        init_values = []
        for key in initial_keys:
            value = config.get(key)
            if not is_finite_number(value):
                add(ERROR_INITIAL, key, f"initial count {key} must be a finite number, got {value!r}")
            elif value < 0:
                add(ERROR_NEGATIVE, key, f"initial count {key} must be non-negative, got {value}")
            else:
                init_values.append(float(value))
        if initial_keys and population_ok and len(init_values) == len(initial_keys):
            total = sum(init_values)
            if abs(total - float(population)) > 0.5:
                add(
                    ERROR_INITIAL,
                    "initial_conditions",
                    f"initial conditions {' + '.join(initial_keys)} sum to {total:g}, "
                    f"but population N={population}",
                )

        # Time parameters
        days = config.get("days")
        if not (is_integer_value(days) and days > 0):
            add(ERROR_TIME, "days", f"days must be a positive integer, got {days!r}")
        dt = config.get("dt", 1.0)
        if not is_finite_number(dt):
            add(ERROR_TIME, "dt", f"dt must be a finite number in (0, 1], got {dt!r}")
        elif not 0.0 < float(dt) <= 1.0:
            add(ERROR_TIME, "dt", f"dt must lie in (0, 1], got {dt}")
        return errors

    def validate(self, config, **kwargs):
        """Validate config; raise ValueError listing every anomaly found."""
        if not self.validation_enabled:
            self.last_errors = []
            return []
        errors = self.collect_errors(config, **kwargs)
        self.last_errors = errors
        if errors:
            details = "; ".join(f"[{err.error_code}] {err.message}" for err in errors)
            raise ValueError(f"Invalid parameters: {details}")
        return errors

    @staticmethod
    def anomaly_types(errors):
        """Return the sorted distinct error codes contained in errors."""
        return sorted({err.error_code for err in errors})
