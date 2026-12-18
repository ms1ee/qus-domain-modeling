"""Parameter validation utilities shared by the model classes.

Every anomaly is recorded as a ValidationError.  ValidationError is a
subclass of ValueError, so callers can catch either type.
"""

import math
import numbers


class ValidationError(ValueError):
    """Parameter anomaly with the offending parameter and anomaly type."""

    def __init__(self, parameter_name, anomaly_type, message):
        super().__init__(message)
        self.parameter_name = parameter_name
        self.anomaly_type = anomaly_type
        self.message = message


class ParameterValidator:
    """Collects parameter anomalies and raises them as one ValueError.

    Detected anomaly types:
        invalid_type, invalid_value, negative_value, out_of_range,
        abnormal_population, abnormal_initial_condition,
        incorrect_time_parameter.
    """

    def __init__(self, name="ParameterValidator"):
        self.name = name
        self.errors = []
        self.warnings = []

    def _add(self, parameter_name, anomaly_type, message):
        self.errors.append(ValidationError(parameter_name, anomaly_type, message))
        return False

    @staticmethod
    def _is_real(value):
        return isinstance(value, numbers.Real) and not isinstance(value, bool)

    def check_number(self, name, value):
        """Check that value is a finite real number."""
        if not self._is_real(value):
            return self._add(name, "invalid_type",
                             f"{name} must be a real number, got {value!r}")
        if not math.isfinite(value):
            return self._add(name, "invalid_value",
                             f"{name} must be a finite number, got {value}")
        return True

    def check_non_negative(self, name, value):
        """Check that value is a finite number >= 0."""
        if not self.check_number(name, value):
            return False
        if value < 0:
            return self._add(name, "negative_value",
                             f"{name} must be non-negative, got {value}")
        return True

    def check_positive(self, name, value):
        """Check that value is a finite number > 0."""
        if not self.check_number(name, value):
            return False
        if value <= 0:
            return self._add(name, "out_of_range",
                             f"{name} must be strictly positive, got {value}")
        return True

    def check_range(self, name, value, low, high):
        """Check that low <= value <= high."""
        if not self.check_number(name, value):
            return False
        if not low <= value <= high:
            return self._add(name, "out_of_range",
                             f"{name} must lie in [{low}, {high}], got {value}")
        return True

    def check_integer(self, name, value, minimum=None):
        """Check that value is an integer (optionally >= minimum)."""
        if isinstance(value, bool) or not isinstance(value, numbers.Integral):
            return self._add(name, "invalid_type",
                             f"{name} must be an integer, got {value!r}")
        if minimum is not None and value < minimum:
            return self._add(name, "out_of_range",
                             f"{name} must be >= {minimum}, got {value}")
        return True

    def check_bool(self, name, value):
        """Check that value is a boolean flag."""
        if not isinstance(value, bool):
            return self._add(name, "invalid_type",
                             f"{name} must be True or False, got {value!r}")
        return True

    def check_population(self, population):
        """Check that the total population N is a positive number."""
        if not self.check_number("N", population):
            return False
        if population <= 0:
            return self._add("N", "abnormal_population",
                             f"total population N must be positive, got {population}")
        return True

    def check_initial_conditions(self, population, compartments):
        """Check non-negative initial compartments that must sum to N."""
        ok = True
        for name, value in compartments.items():
            ok = self.check_non_negative(name, value) and ok
        if not ok or not self._is_real(population) or not math.isfinite(population):
            return False
        total = sum(compartments.values())
        if abs(total - population) > 1e-6 * max(1.0, abs(population)):
            return self._add(
                "initial_conditions", "abnormal_initial_condition",
                f"initial compartments sum to {total}, but N={population}")
        return True

    def check_time_parameters(self, days, dt):
        """Check the simulation length (positive int) and time step in (0, 1]."""
        ok = True
        if isinstance(days, bool) or not isinstance(days, numbers.Integral):
            ok = self._add("days", "incorrect_time_parameter",
                           f"days must be a positive integer, got {days!r}")
        elif days <= 0:
            ok = self._add("days", "incorrect_time_parameter",
                           f"days must be a positive integer, got {days}")
        if self.check_number("dt", dt):
            if not 0 < dt <= 1:
                ok = self._add("dt", "incorrect_time_parameter",
                               f"dt must lie in (0, 1], got {dt}")
        else:
            ok = False
        return ok

    def raise_if_invalid(self):
        """Raise a ValidationError describing all collected anomalies."""
        if not self.errors:
            return
        first = self.errors[0]
        joined = "; ".join(err.message for err in self.errors)
        raise ValidationError(first.parameter_name, first.anomaly_type,
                              f"{self.name}: {joined}")
