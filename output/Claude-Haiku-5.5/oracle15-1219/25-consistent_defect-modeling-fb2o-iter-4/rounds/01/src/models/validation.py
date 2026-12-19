"""Parameter validation utilities shared by all model classes.

Detected anomaly categories:
    negative_value, out_of_range, abnormal_initial_condition,
    incorrect_time_parameter, abnormal_population, non_finite_value,
    invalid_type
"""

import math
import numbers
from dataclasses import dataclass
from typing import List


@dataclass
class ValidationIssue:
    """A single detected parameter anomaly."""

    issue_type: str
    parameter_name: str
    message: str


def is_real_number(value):
    """True for int/float/numpy real scalars, excluding booleans."""
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def is_integer_valued(value):
    """True for finite real numbers whose value is an integer."""
    return is_real_number(value) and math.isfinite(value) and float(value).is_integer()


def reproduction_number(beta, gamma):
    """Basic reproduction number beta/gamma; infinite when gamma is zero.

    Division by zero is avoided explicitly so that gamma=0 (no recovery) is handled.
    """
    if gamma == 0:
        return math.inf
    return beta / gamma


class ParameterValidator:
    """Collects parameter anomalies and raises a ValueError with specific messages."""

    def __init__(self, validator_name="generic"):
        self.validator_name = validator_name
        self.issues: List[ValidationIssue] = []
        self.notes: List[str] = []

    def _report(self, issue_type, parameter_name, message):
        self.issues.append(ValidationIssue(issue_type, parameter_name, message))

    def has_errors(self):
        """True if at least one anomaly was recorded."""
        return bool(self.issues)

    def error_messages(self):
        """List of human-readable error messages."""
        return [issue.message for issue in self.issues]

    def raise_if_invalid(self):
        """Raise ValueError listing every recorded anomaly."""
        if self.issues:
            joined = "; ".join(self.error_messages())
            raise ValueError(f"Invalid {self.validator_name} parameters: {joined}")

    def check_finite(self, name, value):
        """Check that value is a finite real number."""
        if not is_real_number(value) or not math.isfinite(value):
            self._report("non_finite_value", name,
                         f"{name} must be a finite number, got {value!r}")
            return False
        return True

    def check_non_negative(self, name, value):
        """Check that value is a finite, non-negative number."""
        if not self.check_finite(name, value):
            return False
        if value < 0:
            self._report("negative_value", name,
                         f"{name} must be non-negative, got {value}")
            return False
        return True

    def check_positive(self, name, value):
        """Check that value is a finite, strictly positive number."""
        if not self.check_finite(name, value):
            return False
        if value <= 0:
            self._report("out_of_range", name,
                         f"{name} must be strictly positive, got {value}")
            return False
        return True

    def check_range(self, name, value, low, high):
        """Check that value lies in the closed interval [low, high]."""
        if not self.check_finite(name, value):
            return False
        if not (low <= value <= high):
            self._report("out_of_range", name,
                         f"{name} must lie in [{low}, {high}], got {value}")
            return False
        return True

    def check_positive_integer(self, name, value):
        """Check that value is a strictly positive integer."""
        if not is_integer_valued(value) or value <= 0:
            self._report("out_of_range", name,
                         f"{name} must be a positive integer, got {value!r}")
            return False
        return True

    def check_bool(self, name, value):
        """Check that value is a boolean flag."""
        if not isinstance(value, bool):
            self._report("invalid_type", name,
                         f"{name} must be a boolean, got {value!r}")
            return False
        return True

    def check_population(self, N):
        """Check that the total population is a positive integer."""
        if not is_integer_valued(N) or N <= 0:
            self._report("abnormal_population", "N",
                         f"total population N must be a positive integer, got {N!r}")
            return False
        return True

    def check_initial_conditions(self, values, N=None):
        """Check initial compartment values: non-negative and summing to N."""
        ok = True
        for name, value in values.items():
            if not self.check_finite(name, value):
                ok = False
                continue
            if value < 0:
                self._report("abnormal_initial_condition", name,
                             f"initial value {name} must be non-negative, got {value}")
                ok = False
        if ok and N is not None and is_real_number(N) and math.isfinite(N):
            total = float(sum(values.values()))
            if not math.isclose(total, float(N), rel_tol=1e-9, abs_tol=1e-6):
                self._report("abnormal_initial_condition", "+".join(values),
                             f"initial compartments sum to {total:g}, but N={float(N):g}")
                ok = False
        return ok

    def check_time(self, days, dt):
        """Check the simulation length (integer days) and the time step."""
        ok = True
        if not (is_integer_valued(days) and days > 0):
            self._report("incorrect_time_parameter", "days",
                         f"simulation days must be a positive integer, got {days!r}")
            ok = False
        if not self.check_finite("dt", dt):
            return False
        if dt <= 0:
            self._report("incorrect_time_parameter", "dt",
                         f"time step dt must be positive, got {dt}")
            ok = False
        elif ok and dt > days:
            self._report("incorrect_time_parameter", "dt",
                         f"time step dt={dt} cannot exceed simulation days={days}")
            ok = False
        return ok
