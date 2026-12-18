"""Shared numerical helpers and parameter validation for all epidemic models.

* ``rk4_integrate`` is a fixed-step classical Runge-Kutta integrator that
  samples the state once per day.
* ``ValidationCollector`` gathers every parameter anomaly found in a
  configuration so that one descriptive ``ValueError`` can be raised.
"""

import math
from dataclasses import dataclass

import numpy as np


@dataclass
class ValidationIssue:
    """One detected parameter anomaly."""

    parameterName: str
    anomalyType: str
    errorMessage: str


def is_number(value):
    """Return True when ``value`` is a finite real number (bool is rejected)."""
    if isinstance(value, bool):
        return False
    if not isinstance(value, (int, float, np.integer, np.floating)):
        return False
    return math.isfinite(float(value))


class ValidationCollector:
    """Accumulates parameter anomalies so all problems are reported at once."""

    NOT_NUMBER = "non-numeric or non-finite value"
    NEGATIVE = "negative value"
    OUT_OF_RANGE = "out-of-range parameter"
    INITIAL = "abnormal initial condition"
    TIME = "incorrect time parameter"
    POPULATION = "abnormal population value"
    DIVISION = "division-by-zero risk"

    def __init__(self):
        self.issues = []

    def add(self, name, anomaly, message):
        """Record one anomaly."""
        self.issues.append(ValidationIssue(name, anomaly, message))

    def check_non_negative(self, name, value):
        """Check that a value is a finite, non-negative number."""
        if not is_number(value):
            self.add(name, self.NOT_NUMBER,
                     f"parameter '{name}' must be a finite number, got {value!r}")
            return False
        if value < 0:
            self.add(name, self.NEGATIVE,
                     f"parameter '{name}' must be non-negative, got {value}")
            return False
        return True

    def check_in_range(self, name, value, low, high):
        """Check that a value is a finite number inside [low, high]."""
        if not is_number(value):
            self.add(name, self.NOT_NUMBER,
                     f"parameter '{name}' must be a finite number, got {value!r}")
            return False
        if not low <= value <= high:
            self.add(name, self.OUT_OF_RANGE,
                     f"parameter '{name}' must lie in [{low}, {high}], got {value}")
            return False
        return True

    def check_population(self, N):
        """Check that the total population is a positive integer."""
        if not is_number(N):
            self.add("N", self.POPULATION,
                     f"population N must be a finite number, got {N!r}")
            return False
        if N <= 0 or not float(N).is_integer():
            self.add("N", self.POPULATION,
                     f"population N must be a positive integer, got {N}")
            return False
        return True

    def check_compartments(self, N, compartments):
        """Check non-negativity of initial compartments and that they sum to N."""
        ok = [self.check_non_negative(key, value) for key, value in compartments.items()]
        all_ok = all(ok)
        if all_ok and is_number(N):
            total = float(sum(compartments.values()))
            if abs(total - float(N)) > 1e-6 * max(1.0, float(N)):
                names = ", ".join(compartments)
                self.add("initial_conditions", self.INITIAL,
                         f"initial compartments ({names}) sum to {total:g}, "
                         f"which must equal N={N}")
                return False
        return all_ok

    def check_time(self, days, dt):
        """Check the simulation length (positive integer days) and time step (0 < dt <= 1)."""
        if isinstance(days, bool) or not isinstance(days, (int, np.integer)) or days <= 0:
            self.add("days", self.TIME,
                     f"simulation length 'days' must be a positive integer, got {days!r}")
        if not is_number(dt):
            self.add("dt", self.TIME, f"time step 'dt' must be a finite number, got {dt!r}")
        elif not 0 < dt <= 1:
            self.add("dt", self.TIME,
                     f"time step 'dt' must satisfy 0 < dt <= 1 day, got {dt}")


def raise_for_issues(issues, model_name):
    """Raise ValueError listing every anomaly, if there are any."""
    if issues:
        details = "; ".join(issue.errorMessage for issue in issues)
        raise ValueError(f"{model_name} parameter error: {details}")


def steps_per_day(dt):
    """Number of integrator sub-steps per simulated day for step size dt (days)."""
    if not is_number(dt) or not 0 < dt <= 1:
        raise ValueError(f"time step dt must satisfy 0 < dt <= 1 day, got {dt!r}")
    return max(1, int(round(1.0 / dt)))


def rk4_integrate(deriv, y0, days, dt):
    """Integrate ``dy/dt = deriv(t, y)`` with RK4 and return one state per day.

    Args:
        deriv: callable returning the derivative numpy array.
        y0: initial state (sequence of floats).
        days: number of simulated days.
        dt: time step in days (0 < dt <= 1).

    Returns:
        numpy array of shape (days + 1, n_states); row k is the state at day k.
    """
    n_sub = steps_per_day(dt)
    h = 1.0 / n_sub
    y = np.array(y0, dtype=float)
    out = np.empty((days + 1, y.size))
    out[0] = y
    t = 0.0
    for day in range(days):
        for _ in range(n_sub):
            k1 = deriv(t, y)
            k2 = deriv(t + h / 2.0, y + h / 2.0 * k1)
            k3 = deriv(t + h / 2.0, y + h / 2.0 * k2)
            k4 = deriv(t + h, y + h * k3)
            y = y + h / 6.0 * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            t += h
        out[day + 1] = y
    if not np.all(np.isfinite(out)):
        raise FloatingPointError("numerical integration produced non-finite values; "
                                 "check parameters or reduce dt")
    return out
