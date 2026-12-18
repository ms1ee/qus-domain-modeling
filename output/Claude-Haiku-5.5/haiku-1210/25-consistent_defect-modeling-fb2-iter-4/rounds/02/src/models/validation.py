"""Parameter validation shared by all epidemic models.

Detects anomalies (negative values, out-of-range parameters, abnormal initial
conditions, incorrect time parameters, abnormal population values, non-numeric or
non-finite inputs) and reports each problem as a ValidationError with a message.
"""
from __future__ import annotations

import math
import numbers
from dataclasses import dataclass, field

ANOMALY_TYPES = (
    "non_numeric_value",
    "non_finite_value",
    "negative_value",
    "out_of_range",
    "abnormal_initial_condition",
    "incorrect_time_parameter",
    "abnormal_population",
)

# Rates larger than this are treated as unrealistic (out_of_range).
MAX_REASONABLE_RATE = 100.0


@dataclass
class ValidationError:
    """A single detected parameter problem."""

    parameter_name: str
    error_type: str
    message: str

    def __str__(self) -> str:
        return f"{self.parameter_name} [{self.error_type}]: {self.message}"


@dataclass
class ParameterValidator:
    """Validates model configurations and collects errors and warnings."""

    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    anomaly_types_detected: int = 0

    def _add(self, name: str, error_type: str, message: str) -> None:
        self.errors.append(ValidationError(name, error_type, message))

    def _number(self, cfg: dict, name: str):
        """Return the parameter as float, or None (and record an error) if invalid."""
        value = cfg.get(name)
        if value is None or isinstance(value, bool) or not isinstance(value, numbers.Real):
            self._add(name, "non_numeric_value", f"{name} must be a real number, got {value!r}")
            return None
        if not math.isfinite(value):
            self._add(name, "non_finite_value", f"{name} must be finite, got {value}")
            return None
        return float(value)

    def validate(self, cfg: dict, rates=(), initial=(), bounds=None) -> list:
        """Run all checks and return the list of ValidationError objects found."""
        self.errors = []
        self.warnings = []

        # Population
        population = self._number(cfg, "N")
        if population is not None and (population <= 0 or population != int(population)):
            self._add("N", "abnormal_population",
                      f"population N must be a positive integer, got {population}")
            population = None

        # Rates (negative values are errors, zero is allowed)
        for name in rates:
            value = self._number(cfg, name)
            if value is None:
                continue
            if value < 0:
                self._add(name, "negative_value", f"{name} must be non-negative, got {value}")
            elif value > MAX_REASONABLE_RATE:
                self._add(name, "out_of_range",
                          f"{name}={value} exceeds the plausible range (<= {MAX_REASONABLE_RATE})")

        # Explicit bounds for bounded parameters
        for name, (low, high) in (bounds or {}).items():
            value = self._number(cfg, name)
            if value is not None and not (low <= value <= high):
                self._add(name, "out_of_range", f"{name} must lie in [{low}, {high}], got {value}")

        # Initial conditions (zero is a valid boundary value)
        values = {}
        for name in initial:
            value = self._number(cfg, name)
            if value is None:
                continue
            if value < 0:
                self._add(name, "abnormal_initial_condition",
                          f"initial value {name} must be non-negative, got {value}")
            else:
                values[name] = value
        if population is not None and len(values) == len(initial):
            total = sum(values.values())
            if abs(total - population) > 1e-9:
                self._add("initial_conditions", "abnormal_initial_condition",
                          f"initial values {dict(values)} sum to {total:g}, but N = {population:g}")

        # Time parameters: zero days is a valid boundary (returns only the initial state)
        days = self._number(cfg, "days")
        if days is not None and (days < 0 or days != int(days)):
            self._add("days", "incorrect_time_parameter",
                      f"simulation length must be a non-negative integer number of days, got {days}")
            days = None
        dt = self._number(cfg, "dt")
        if dt is not None:
            if dt <= 0:
                self._add("dt", "incorrect_time_parameter", f"time step dt must be positive, got {dt}")
            elif dt > 1:
                self._add("dt", "incorrect_time_parameter",
                          f"time step dt={dt} must not exceed 1 day")
            elif days is not None and days > 0 and dt > days:
                self._add("dt", "incorrect_time_parameter",
                          f"time step dt={dt} exceeds the simulation length {days:g} days")

        # Edge case that is valid but noteworthy
        if cfg.get("gamma") == 0:
            self.warnings.append("gamma=0: no recovery; the SIR model reduces to the SI model "
                                 "and R0 = beta/gamma is infinite")

        self.anomaly_types_detected = len({e.error_type for e in self.errors})
        return list(self.errors)

    def ensure_valid(self, cfg: dict, **kwargs) -> "ParameterValidator":
        """Validate and raise ValueError with all error messages if any problem exists."""
        errors = self.validate(cfg, **kwargs)
        if errors:
            raise ValueError("Invalid model parameters: " + "; ".join(str(e) for e in errors))
        return self
