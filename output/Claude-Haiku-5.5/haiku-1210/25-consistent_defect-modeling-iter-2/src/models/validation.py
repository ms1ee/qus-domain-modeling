"""Parameter validation and result-consistency checks for the epidemic models."""

import logging
import math
from dataclasses import dataclass, field
from typing import Dict, List

import numpy as np

logger = logging.getLogger(__name__)

MAX_POPULATION = 10 ** 10
MAX_RATE = 100.0

CATEGORY_NEGATIVE = "negative value"
CATEGORY_OUT_OF_RANGE = "out-of-range parameter"
CATEGORY_INITIAL = "abnormal initial condition"
CATEGORY_TIME = "incorrect time parameter"
CATEGORY_POPULATION = "abnormal population value"

COMPARTMENT_KEYS = ("S", "E", "I", "Sq", "Eq", "H", "R")


@dataclass
class ValidationError:
    """A single detected parameter anomaly."""

    parameter_name: str
    message: str
    category: str = ""

    def __str__(self):
        return f"[{self.category}] {self.parameter_name}: {self.message}"


def is_finite_number(value):
    """True if ``value`` is a finite real number (bool excluded)."""
    if isinstance(value, (bool, np.bool_)):
        return False
    if not isinstance(value, (int, float, np.integer, np.floating)):
        return False
    return math.isfinite(float(value))


def is_integer_value(value):
    """True if ``value`` is an integer or an integer-valued finite float."""
    if isinstance(value, (bool, np.bool_)):
        return False
    if isinstance(value, (int, np.integer)):
        return True
    if isinstance(value, (float, np.floating)):
        return math.isfinite(float(value)) and float(value).is_integer()
    return False


class ParameterValidator:
    """Detects parameter anomalies and raises ``ValueError`` with clear messages.

    Anomaly categories detected: negative values, out-of-range parameters,
    abnormal initial conditions, incorrect time parameters and abnormal
    population values.
    """

    def __init__(self):
        self.anomaly_types_detected = 0
        self.errors: List[ValidationError] = []

    def collect(self, population, initial, rates, days, dt):
        """Return the list of ValidationError objects for the given parameters."""
        errors = []
        categories = set()

        def add(name, message, category):
            errors.append(ValidationError(name, message, category))
            categories.add(category)

        population_ok = is_integer_value(population) and population > 0
        if not population_ok:
            add("N", f"population must be a positive integer, got {population!r}",
                CATEGORY_POPULATION)
        elif population > MAX_POPULATION:
            add("N", f"population {population} exceeds the supported maximum {MAX_POPULATION}",
                CATEGORY_POPULATION)

        initial_ok = True
        for name, value in initial.items():
            if not is_finite_number(value):
                initial_ok = False
                add(name, f"initial value must be a finite number, got {value!r}",
                    CATEGORY_INITIAL)
            elif value < 0:
                initial_ok = False
                add(name, f"initial value cannot be negative, got {value}",
                    CATEGORY_NEGATIVE)

        if initial_ok and population_ok:
            total = sum(initial.values())
            if abs(total - population) > 1e-9 * max(population, 1):
                add("initial_conditions",
                    f"initial values sum to {total}, but population N={population}",
                    CATEGORY_INITIAL)

        for name, value in rates.items():
            if not is_finite_number(value):
                add(name, f"rate must be a finite number, got {value!r}",
                    CATEGORY_OUT_OF_RANGE)
            elif value < 0:
                add(name, f"rate cannot be negative, got {value}", CATEGORY_NEGATIVE)
            elif value > MAX_RATE:
                add(name, f"rate {value} is outside the valid range [0, {MAX_RATE}]",
                    CATEGORY_OUT_OF_RANGE)

        if not (is_integer_value(days) and days > 0):
            add("days", f"simulation length must be a positive integer, got {days!r}",
                CATEGORY_TIME)

        if not (is_finite_number(dt) and dt > 0):
            add("dt", f"time step must be a positive number, got {dt!r}", CATEGORY_TIME)
        elif dt > 1:
            add("dt", f"time step {dt} exceeds one day", CATEGORY_TIME)
        else:
            k = int(round(1.0 / dt))
            if k < 1 or abs(1.0 / k - dt) > 1e-9:
                add("dt", f"time step {dt} must divide one day evenly (e.g. 1, 0.5, 0.1)",
                    CATEGORY_TIME)

        self.errors = errors
        self.anomaly_types_detected = len(categories)
        return errors

    def check(self, population, initial, rates, days, dt):
        """Raise ``ValueError`` listing every detected anomaly (no-op if valid)."""
        errors = self.collect(population, initial, rates, days, dt)
        if errors:
            details = "; ".join(str(err) for err in errors)
            raise ValueError(f"invalid model parameters: {details}")

    def validate_sir(self, cfg):
        """Validate an SIR configuration dictionary."""
        self.check(
            cfg["N"],
            {"S0": cfg["S0"], "I0": cfg["I0"], "R0": cfg["R0"]},
            {"beta": cfg["beta"], "gamma": cfg["gamma"]},
            cfg["days"],
            cfg["dt"],
        )


def check_result_consistency(arrays: Dict[str, np.ndarray], population, rel_tol=1e-6):
    """Return a list of consistency problems found in simulation output.

    Checks for non-finite values, negative compartments and drift of the total
    population away from ``population``.
    """
    issues = []
    keys = [key for key in arrays if key in COMPARTMENT_KEYS]
    if not keys:
        return issues
    for key in keys:
        values = np.asarray(arrays[key], dtype=float)
        if not np.all(np.isfinite(values)):
            issues.append(f"{key} contains non-finite values")
        elif values.min() < -rel_tol * population:
            issues.append(f"{key} becomes negative (min {values.min():.4g})")
    total = sum(np.asarray(arrays[key], dtype=float) for key in keys)
    if not np.allclose(total, population, rtol=rel_tol, atol=rel_tol * population):
        deviation = float(np.max(np.abs(total - population)))
        issues.append(f"total population drifts from N={population} "
                      f"(max deviation {deviation:.4g})")
    return issues
