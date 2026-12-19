"""Parameter validation shared by all epidemic models.

Anomalies are grouped into categories so that the number of distinct anomaly
types detected can be reported. Every problem produces a specific message.
"""

from __future__ import annotations

import math
from numbers import Real
from typing import Any, List, Set

CATEGORY_TYPE = "invalid parameter type"
CATEGORY_NEGATIVE = "negative value"
CATEGORY_RANGE = "out-of-range parameter"
CATEGORY_INITIAL = "abnormal initial condition"
CATEGORY_TIME = "incorrect time parameter"
CATEGORY_POPULATION = "abnormal population value"


class ParameterValidator:
    """Collects parameter anomalies and raises a ``ValueError`` on demand."""

    def __init__(self) -> None:
        self.messages: List[str] = []
        self._categories: Set[str] = set()

    @property
    def anomaly_types_detected(self) -> int:
        """Number of distinct anomaly categories found so far."""
        return len(self._categories)

    @property
    def is_valid(self) -> bool:
        """True when no anomaly has been recorded."""
        return not self.messages

    def _add(self, category: str, message: str) -> None:
        self._categories.add(category)
        self.messages.append(f"{category}: {message}")

    @staticmethod
    def _is_real(value: Any) -> bool:
        """True for finite real numbers (bool is excluded)."""
        if isinstance(value, bool) or not isinstance(value, Real):
            return False
        return math.isfinite(float(value))

    def check_type(self, name: str, value: Any) -> bool:
        """Verify that ``value`` is a finite number."""
        if not self._is_real(value):
            self._add(
                CATEGORY_TYPE,
                f"'{name}' must be a finite number, got {value!r}",
            )
            return False
        return True

    def check_population(self, name: str, value: Any) -> None:
        """Verify that a population size is a positive integer."""
        if not self.check_type(name, value):
            return
        if value <= 0:
            self._add(
                CATEGORY_POPULATION,
                f"population '{name}' must be positive, got {value}",
            )
        elif float(value) != int(value):
            self._add(
                CATEGORY_POPULATION,
                f"population '{name}' must be an integer, got {value}",
            )

    def check_rate(self, name: str, value: Any, upper: float | None = None) -> None:
        """Verify that a rate is non-negative and optionally below ``upper``."""
        if not self.check_type(name, value):
            return
        if value < 0:
            self._add(
                CATEGORY_NEGATIVE,
                f"rate '{name}' must be non-negative, got {value}",
            )
        elif upper is not None and value > upper:
            self._add(
                CATEGORY_RANGE,
                f"'{name}' = {value} exceeds the allowed maximum {upper}",
            )

    def check_initial_conditions(self, population: Any, compartments: dict) -> None:
        """Verify initial compartment counts against the total population."""
        all_valid = True
        for name, value in compartments.items():
            if not self.check_type(name, value):
                all_valid = False
                continue
            if value < 0:
                self._add(
                    CATEGORY_NEGATIVE,
                    f"initial count '{name}' must be non-negative, got {value}",
                )
        if all_valid and self._is_real(population):
            total = float(sum(compartments.values()))
            if total > float(population):
                self._add(
                    CATEGORY_INITIAL,
                    f"initial compartments sum to {total:g}, exceeding "
                    f"population {population}",
                )

    def check_time(self, days: Any, dt: Any) -> None:
        """Verify the simulation length and the integration step."""
        days_ok = self.check_type("days", days)
        if days_ok and (days <= 0 or float(days) != int(days)):
            self._add(
                CATEGORY_TIME,
                f"'days' must be a positive integer, got {days}",
            )
        if self.check_type("dt", dt):
            if dt <= 0:
                self._add(
                    CATEGORY_TIME,
                    f"time step 'dt' must be positive, got {dt}",
                )
            elif days_ok and days > 0 and dt > days:
                self._add(
                    CATEGORY_TIME,
                    f"time step dt={dt} exceeds the simulation length {days} days",
                )

    def raise_if_invalid(self, model_name: str) -> None:
        """Raise ``ValueError`` listing every recorded anomaly."""
        if self.messages:
            raise ValueError(
                f"Invalid {model_name} model parameters: " + "; ".join(self.messages)
            )
