"""Parameter validation for the infectious disease models.

Detects several classes of parameter anomalies (missing or non-numeric values,
non-finite values, negative rates, out-of-range values, abnormal populations,
abnormal initial conditions and incorrect time parameters) and reports a
specific message for each one.
"""

from __future__ import annotations

import logging
import math
import numbers
from collections.abc import Iterable, Mapping

logger = logging.getLogger(__name__)


class ValidationError:
    """A single detected parameter anomaly."""

    def __init__(self, parameter_name: str, error_code: str, message: str) -> None:
        self.parameter_name = parameter_name
        self.error_code = error_code
        self.message = message

    def __str__(self) -> str:
        return f"[{self.error_code}] {self.parameter_name}: {self.message}"

    def __repr__(self) -> str:
        return (
            f"ValidationError({self.parameter_name!r}, "
            f"{self.error_code!r}, {self.message!r})"
        )


class ParameterValidator:
    """Collects parameter anomalies for a model configuration."""

    RATE_UPPER_BOUND = 100.0
    POPULATION_UPPER_BOUND = 1e10
    SUM_TOLERANCE = 1e-6

    def __init__(self, strict_mode: bool = True) -> None:
        self.strict_mode = strict_mode
        self.errors: list[ValidationError] = []

    def validate(
        self,
        params: Mapping,
        rates: Iterable[str] = (),
        initial: Iterable[str] = (),
        population_key: str | None = "N",
        check_sum: bool = True,
        time_keys: tuple[str, str] | None = ("days", "dt"),
    ) -> list[ValidationError]:
        """Validate a parameter mapping and return all detected anomalies."""
        self.errors = []
        rates = tuple(rates)
        initial = tuple(initial)
        population = None
        if population_key is not None:
            population = self._check_population(params, population_key)
        for name in rates:
            self._check_rate(params, name)
        for name in initial:
            self._check_initial(params, name, population)
        if check_sum and population is not None and initial:
            self._check_sum(params, initial, population)
        if time_keys is not None:
            self._check_time(params, time_keys[0], time_keys[1])
        return list(self.errors)

    # ------------------------------------------------------------------ helpers
    def _add(self, name: str, code: str, message: str) -> None:
        self.errors.append(ValidationError(name, code, message))

    def _range_error(self, name: str, code: str, message: str) -> None:
        """Out-of-range values are errors in strict mode and warnings otherwise."""
        if self.strict_mode:
            self._add(name, code, message)
        else:
            logger.warning("%s: %s", name, message)

    def _number(self, params: Mapping, name: str, report: bool = True) -> float | None:
        """Return a finite float for ``params[name]`` or None (recording an error)."""
        if name not in params or params[name] is None:
            if report:
                self._add(name, "MISSING_PARAMETER", "required parameter is missing")
            return None
        value = params[name]
        if isinstance(value, bool) or not isinstance(value, numbers.Real):
            if report:
                self._add(
                    name,
                    "NON_NUMERIC",
                    f"expected a real number, got {value!r}",
                )
            return None
        value = float(value)
        if not math.isfinite(value):
            if report:
                self._add(name, "NON_FINITE", f"value {value} is not finite")
            return None
        return value

    def _check_population(self, params: Mapping, key: str) -> float | None:
        value = self._number(params, key)
        if value is None:
            return None
        if value <= 0:
            self._add(
                key,
                "INVALID_POPULATION",
                f"population must be positive, got {value:g}",
            )
            return None
        if abs(value - round(value)) > 1e-9:
            self._add(
                key,
                "INVALID_POPULATION",
                f"population must be an integer, got {value:g}",
            )
        if value > self.POPULATION_UPPER_BOUND:
            self._range_error(
                key,
                "OUT_OF_RANGE",
                f"population {value:g} exceeds the upper bound "
                f"{self.POPULATION_UPPER_BOUND:g}",
            )
        return value

    def _check_rate(self, params: Mapping, name: str) -> None:
        value = self._number(params, name)
        if value is None:
            return
        if value < 0:
            self._add(
                name,
                "NEGATIVE_VALUE",
                f"rate must be non-negative, got {value:g}",
            )
        elif value > self.RATE_UPPER_BOUND:
            self._range_error(
                name,
                "OUT_OF_RANGE",
                f"rate {value:g} exceeds the upper bound {self.RATE_UPPER_BOUND:g}",
            )

    def _check_initial(self, params: Mapping, name: str, population: float | None) -> None:
        value = self._number(params, name)
        if value is None:
            return
        if value < 0:
            self._add(
                name,
                "INVALID_INITIAL_CONDITION",
                f"initial count must be non-negative, got {value:g}",
            )
        elif population is not None and value > population * (1 + self.SUM_TOLERANCE):
            self._add(
                name,
                "INVALID_INITIAL_CONDITION",
                f"initial count {value:g} exceeds the population {population:g}",
            )

    def _check_sum(self, params: Mapping, initial: tuple, population: float) -> None:
        values = []
        for name in initial:
            raw = params.get(name)
            if isinstance(raw, bool) or not isinstance(raw, numbers.Real):
                return  # reported elsewhere
            if not math.isfinite(float(raw)):
                return  # reported elsewhere
            values.append(float(raw))
        total = sum(values)
        if abs(total - population) > self.SUM_TOLERANCE * max(1.0, population):
            self._add(
                "initial_conditions",
                "INVALID_INITIAL_CONDITION",
                f"initial compartments {', '.join(initial)} sum to {total:g}, "
                f"expected population N={population:g}",
            )

    def _check_time(self, params: Mapping, days_key: str, dt_key: str) -> None:
        days = self._number(params, days_key)
        if days is not None and (days < 1 or abs(days - round(days)) > 1e-9):
            self._add(
                days_key,
                "INVALID_TIME_PARAMETER",
                f"simulation length must be a positive integer number of days, got {days:g}",
            )
        dt = self._number(params, dt_key)
        if dt is not None:
            if dt <= 0 or dt > 1:
                self._add(
                    dt_key,
                    "INVALID_TIME_PARAMETER",
                    f"time step must satisfy 0 < dt <= 1, got {dt:g}",
                )
            elif abs(1.0 / dt - round(1.0 / dt)) > 1e-6:
                self._add(
                    dt_key,
                    "INVALID_TIME_PARAMETER",
                    f"1/dt must be an integer so days split evenly into steps, got dt={dt:g}",
                )


def raise_on_errors(errors: list[ValidationError]) -> None:
    """Raise ValueError listing every validation error, if any."""
    if errors:
        raise ValueError("Invalid parameters: " + "; ".join(str(e) for e in errors))
