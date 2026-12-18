"""Parameter validation shared by all epidemic models (PRD 2.1 and 2.6).

Detected anomaly types (each has its own error code):
    MISSING_PARAMETER, NON_NUMERIC, NON_FINITE, NEGATIVE_PARAMETER,
    OUT_OF_RANGE, POPULATION_INVALID, TIME_INVALID, INITIAL_CONDITION,
    INVALID_COUNT.
"""
from __future__ import annotations

import math


class ValidationError(ValueError):
    """Raised when a parameter, initial condition or time setting is invalid.

    It subclasses ValueError, so callers may catch either type. The message
    is human-readable and names the offending parameter and value.
    """

    def __init__(self, error_code: str, message: str):
        super().__init__(message)
        self.error_code = error_code
        self.message = message


class ParameterValidator:
    """Checks model parameters and converts them to clean Python numbers."""

    def __init__(self, name: str = "model"):
        self.name = name

    @staticmethod
    def _fail(code: str, message: str):
        raise ValidationError(code, message)

    def check_missing(self, config: dict, keys) -> bool:
        """Ensure every required key is present and not None."""
        missing = [key for key in keys if config.get(key) is None]
        if missing:
            self._fail("MISSING_PARAMETER",
                       f"{self.name}: missing required parameter(s): {', '.join(missing)}")
        return True

    def check_finite(self, name: str, value) -> float:
        """Convert to float and reject NaN/inf or non-numeric values."""
        try:
            number = float(value)
        except (TypeError, ValueError):
            self._fail("NON_NUMERIC", f"parameter '{name}' must be numeric, got {value!r}")
        if not math.isfinite(number):
            self._fail("NON_FINITE", f"parameter '{name}' must be finite, got {value!r}")
        return number

    def check_non_negative(self, name: str, value) -> float:
        """Reject negative values (e.g. negative beta)."""
        number = self.check_finite(name, value)
        if number < 0:
            self._fail("NEGATIVE_PARAMETER",
                       f"parameter '{name}' must be non-negative, got {number:g}")
        return number

    def check_in_range(self, name: str, value, low: float, high: float) -> float:
        """Reject values outside the closed interval [low, high]."""
        number = self.check_finite(name, value)
        if not low <= number <= high:
            self._fail("OUT_OF_RANGE",
                       f"parameter '{name}' must lie in [{low:g}, {high:g}], got {number:g}")
        return number

    def check_positive_int(self, name: str, value, minimum: int = 1) -> int:
        """Require an integer not smaller than ``minimum``."""
        number = self.check_finite(name, value)
        if number != int(number) or number < minimum:
            self._fail("INVALID_COUNT",
                       f"parameter '{name}' must be an integer >= {minimum}, got {value}")
        return int(number)

    def check_population(self, value) -> int:
        """Population must be a positive integer."""
        number = self.check_finite("N", value)
        if number <= 0 or number != int(number):
            self._fail("POPULATION_INVALID",
                       f"population N must be a positive integer, got {value}")
        return int(number)

    def check_days(self, value) -> int:
        """Simulation length must be a positive integer number of days."""
        number = self.check_finite("days", value)
        if number <= 0 or number != int(number):
            self._fail("TIME_INVALID",
                       f"simulation length 'days' must be a positive integer, got {value}")
        return int(number)

    def check_dt(self, value) -> float:
        """Time step must satisfy 0 < dt <= 1 day."""
        number = self.check_finite("dt", value)
        if not 0 < number <= 1:
            self._fail("TIME_INVALID",
                       f"time step 'dt' must satisfy 0 < dt <= 1 day, got {value}")
        return number

    def check_initial_conditions(self, population: int, initial: dict) -> bool:
        """Each compartment must be non-negative and the sum must equal N."""
        total = 0.0
        for name, value in initial.items():
            number = self.check_non_negative(name, value)
            if number > population:
                self._fail("INITIAL_CONDITION",
                           f"initial value '{name}'={number:g} exceeds population N={population}")
            total += number
        if abs(total - population) > 1e-6 * max(1.0, float(population)):
            self._fail("INITIAL_CONDITION",
                       f"initial compartments sum to {total:g} but population N={population}; "
                       f"they must add up to N")
        return True
