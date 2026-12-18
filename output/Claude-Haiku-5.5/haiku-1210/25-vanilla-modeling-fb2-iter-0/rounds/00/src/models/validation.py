"""Parameter validation shared by the infectious disease models.

Each detected anomaly is recorded as a ValidationError. After all checks have
run, raise_if_invalid() raises one ValueError that lists every anomaly, so the
caller receives clear and specific error messages.

Anomaly types:
    missing_parameter, non_numeric, negative_value, out_of_range,
    division_by_zero, abnormal_initial_condition,
    incorrect_time_parameter, abnormal_population
"""

import math
from dataclasses import dataclass


@dataclass
class ValidationError:
    """One detected parameter anomaly."""

    parameter_name: str
    anomaly_type: str
    message: str

    def __str__(self):
        return f"[{self.anomaly_type}] {self.parameter_name}: {self.message}"


class ParameterValidator:
    """Collects parameter anomalies for one model configuration."""

    def __init__(self, params, model_name):
        self.params = params
        self.model_name = model_name
        self.errors = []
        self._cache = {}

    def add(self, name, anomaly_type, message):
        """Record an anomaly."""
        self.errors.append(ValidationError(name, anomaly_type, message))

    def value(self, name):
        """Return the parameter as a float, or None if it is unusable.

        Each parameter is examined once, so an anomaly is reported only once.
        """
        if name in self._cache:
            return self._cache[name]
        raw = self.params.get(name)
        result = None
        if raw is None:
            self.add(name, "missing_parameter", f"{name} is required but was not provided")
        elif isinstance(raw, bool):
            self.add(name, "non_numeric", f"{name} must be a number, got boolean {raw}")
        else:
            try:
                result = float(raw)
            except (TypeError, ValueError):
                self.add(name, "non_numeric", f"{name} must be a number, got {raw!r}")
            else:
                if not math.isfinite(result):
                    self.add(name, "non_numeric", f"{name} must be finite, got {raw!r}")
                    result = None
        self._cache[name] = result
        return result

    def nonnegative(self, names):
        """Flag negative values."""
        for name in names:
            val = self.value(name)
            if val is not None and val < 0:
                self.add(name, "negative_value", f"{name} must be non-negative, got {val:g}")

    def positive(self, name):
        """Flag values that are not strictly positive."""
        val = self.value(name)
        if val is not None and val <= 0:
            self.add(name, "out_of_range", f"{name} must be strictly positive, got {val:g}")

    def integer(self, name):
        """Flag values that are not whole numbers."""
        val = self.value(name)
        if val is not None and val != math.floor(val):
            self.add(name, "out_of_range", f"{name} must be a whole number, got {val:g}")

    def rate_range(self, names, upper=1.0):
        """Flag rates above the upper bound (negative values are handled elsewhere)."""
        for name in names:
            val = self.value(name)
            if val is not None and val > upper:
                self.add(name, "out_of_range", f"{name} must not exceed {upper:g}, got {val:g}")

    def population(self, name="N"):
        """Flag non-positive total populations."""
        val = self.value(name)
        if val is not None and val <= 0:
            self.add(name, "abnormal_population",
                     f"total population must be positive, got {val:g}")

    def time_parameters(self, days_name="days", dt_name="dt"):
        """Flag invalid simulation length or time step."""
        days = self.value(days_name)
        if days is not None and (days <= 0 or days != math.floor(days)):
            self.add(days_name, "incorrect_time_parameter",
                     f"simulation length must be a positive whole number of days, got {days:g}")
        dt = self.value(dt_name)
        if dt is not None and not 0.0 < dt <= 1.0:
            self.add(dt_name, "incorrect_time_parameter",
                     f"time step must satisfy 0 < dt <= 1, got {dt:g}")

    def nonzero_divisor(self, name, reason):
        """Flag parameters that are used as divisors but equal zero."""
        val = self.value(name)
        if val is not None and val == 0:
            self.add(name, "division_by_zero",
                     f"{name} = 0 causes division by zero: {reason}; use a value > 0")

    def initial_sum(self, names, total_name="N"):
        """Check that the initial compartments add up to the total population."""
        values = [self.value(name) for name in names]
        total = self.value(total_name)
        if total is None or any(v is None for v in values):
            return
        subtotal = sum(values)
        if abs(subtotal - total) > 1e-6 * max(1.0, abs(total)):
            self.add("+".join(names), "abnormal_initial_condition",
                     f"initial values {' + '.join(names)} = {subtotal:g} "
                     f"must equal {total_name} = {total:g}")

    def raise_if_invalid(self):
        """Raise ValueError listing all recorded anomalies."""
        if self.errors:
            details = "; ".join(str(error) for error in self.errors)
            raise ValueError(f"{self.model_name} parameter validation failed: {details}")
