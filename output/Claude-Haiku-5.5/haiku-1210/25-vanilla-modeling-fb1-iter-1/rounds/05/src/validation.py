"""Parameter validation shared by all epidemic models.

Each check appends a :class:`ValidationError` to a :class:`ParameterValidator`
instead of failing immediately, so one ``ValueError`` can report every anomaly
found in a configuration. Anomaly codes are listed as class constants.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from numbers import Real
from typing import List, Mapping, Optional


@dataclass
class ValidationError:
    """A single detected parameter anomaly."""

    parameter_name: str
    error_message: str
    error_code: str

    def __str__(self) -> str:
        return f"[{self.error_code}] {self.parameter_name}: {self.error_message}"


class ParameterValidator:
    """Collects parameter anomalies for one model configuration."""

    NON_NUMERIC = "NON_NUMERIC"
    NEGATIVE_VALUE = "NEGATIVE_VALUE"
    NON_POSITIVE = "NON_POSITIVE"
    OUT_OF_RANGE = "OUT_OF_RANGE"
    ABNORMAL_INITIAL_CONDITION = "ABNORMAL_INITIAL_CONDITION"
    INVALID_TIME = "INVALID_TIME"
    ABNORMAL_POPULATION = "ABNORMAL_POPULATION"
    DIVISION_BY_ZERO = "DIVISION_BY_ZERO"

    def __init__(self, rule_name: str = "parameter_rules",
                 anomaly_type: str = "parameter_anomaly") -> None:
        self.rule_name = rule_name
        self.anomaly_type = anomaly_type
        self.errors: List[ValidationError] = []

    # ------------------------------------------------------------------ helpers
    def add_error(self, parameter_name: str, error_message: str, error_code: str) -> None:
        """Record one anomaly."""
        self.errors.append(ValidationError(parameter_name, error_message, error_code))

    def has_errors(self) -> bool:
        """Return True when at least one anomaly was recorded."""
        return bool(self.errors)

    def report(self) -> str:
        """Return all anomalies as one readable string."""
        return "; ".join(str(error) for error in self.errors)

    def _number(self, name: str, value: object) -> Optional[float]:
        """Return ``value`` as a finite float, or record NON_NUMERIC and return None."""
        if isinstance(value, bool) or not isinstance(value, Real):
            self.add_error(name, f"expected a number, got {value!r}", self.NON_NUMERIC)
            return None
        number = float(value)
        if not math.isfinite(number):
            self.add_error(name, f"value must be finite, got {value}", self.NON_NUMERIC)
            return None
        return number

    @staticmethod
    def _quiet(value: object) -> Optional[float]:
        """Return ``value`` as a finite float without recording errors."""
        if isinstance(value, bool) or not isinstance(value, Real):
            return None
        number = float(value)
        return number if math.isfinite(number) else None

    # ------------------------------------------------------------------ checks
    def check_range(self, name: str, value: object, low: float, high: float) -> None:
        """Check ``low <= value <= high``; negative values get NEGATIVE_VALUE."""
        number = self._number(name, value)
        if number is None:
            return
        if number < low or number > high:
            if number < 0 <= low:
                self.add_error(name, f"{name}={value} is negative; allowed range is [{low}, {high}]",
                               self.NEGATIVE_VALUE)
            else:
                self.add_error(name, f"{name}={value} is outside the allowed range [{low}, {high}]",
                               self.OUT_OF_RANGE)

    def check_positive(self, name: str, value: object) -> None:
        """Check that ``value`` is strictly positive."""
        number = self._number(name, value)
        if number is not None and number <= 0:
            self.add_error(name, f"{name} must be greater than zero, got {value}", self.NON_POSITIVE)

    def check_population(self, population: object) -> None:
        """Check that the population N is a positive integer."""
        number = self._number("N", population)
        if number is None:
            return
        if number <= 0:
            self.add_error("N", f"population N must be positive, got {population}",
                           self.ABNORMAL_POPULATION)
        elif number != math.floor(number):
            self.add_error("N", f"population N must be an integer, got {population}",
                           self.ABNORMAL_POPULATION)

    def check_time(self, days: object, dt: object) -> None:
        """Check the simulation length (positive integer) and step size (0 < dt <= days)."""
        days_value = self._number("days", days)
        if days_value is not None and (days_value <= 0 or days_value != math.floor(days_value)):
            self.add_error("days", f"simulation length days must be a positive integer, got {days}",
                           self.INVALID_TIME)
        dt_value = self._number("dt", dt)
        if dt_value is not None:
            if dt_value <= 0:
                self.add_error("dt", f"time step dt must be positive, got {dt}", self.INVALID_TIME)
            elif days_value is not None and days_value > 0 and dt_value > days_value:
                self.add_error("dt", f"time step dt={dt} is larger than the simulation length days={days}",
                               self.INVALID_TIME)

    def check_initial_conditions(self, population: object, components: Mapping[str, object]) -> None:
        """Check that initial compartment counts are non-negative and sum to N."""
        total = 0.0
        complete = True
        for name, value in components.items():
            number = self._number(name, value)
            if number is None:
                complete = False
                continue
            if number < 0:
                self.add_error(name, f"initial count {name}={value} is negative",
                               self.ABNORMAL_INITIAL_CONDITION)
                complete = False
            else:
                total += number
        pop = self._quiet(population)
        if complete and pop is not None and pop > 0 and abs(total - pop) > 1e-6 * max(1.0, pop):
            self.add_error("initial_conditions",
                           f"initial compartments sum to {total:g}, which does not equal N={pop:g}",
                           self.ABNORMAL_INITIAL_CONDITION)

    def check_nonzero(self, name: str, value: object, purpose: str) -> None:
        """Record DIVISION_BY_ZERO when ``value`` is exactly zero."""
        number = self._quiet(value)
        if number is not None and number == 0.0:
            self.add_error(name, f"{name} = 0 makes {purpose} undefined (division by zero)",
                           self.DIVISION_BY_ZERO)

    def raise_if_invalid(self, model_name: str) -> None:
        """Raise ``ValueError`` listing every recorded anomaly."""
        if self.errors:
            raise ValueError(f"Invalid {model_name} parameters: {self.report()}")
