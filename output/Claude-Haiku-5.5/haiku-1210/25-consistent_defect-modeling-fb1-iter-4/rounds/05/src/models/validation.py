"""Parameter validation shared by all epidemic models.

The validator detects several classes of anomalies:
negative values, out-of-range parameters, abnormal initial conditions,
incorrect time parameters, abnormal population values and non-finite values.
Every message starts with a lowercase category label, for example
"[negative value] beta must be non-negative, got -0.05".
"""

import logging
import math

logger = logging.getLogger(__name__)


class ParameterValidator:
    """Collects parameter anomalies and raises a ValueError with clear messages."""

    NEGATIVE_VALUE = "negative_value"
    OUT_OF_RANGE = "out_of_range"
    ABNORMAL_INITIAL_CONDITION = "abnormal_initial_condition"
    INCORRECT_TIME_PARAMETER = "incorrect_time_parameter"
    ABNORMAL_POPULATION = "abnormal_population"
    NON_FINITE_VALUE = "non_finite_value"

    LABELS = {
        NEGATIVE_VALUE: "negative value",
        OUT_OF_RANGE: "out-of-range parameter",
        ABNORMAL_INITIAL_CONDITION: "abnormal initial condition",
        INCORRECT_TIME_PARAMETER: "incorrect time parameter",
        ABNORMAL_POPULATION: "abnormal population",
        NON_FINITE_VALUE: "non-finite value",
    }

    def __init__(self):
        self.anomalies = []  # list of (anomaly_type, message)

    def _report(self, anomaly_type, message):
        label = self.LABELS.get(anomaly_type, anomaly_type)
        full_message = f"[{label}] {message}"
        self.anomalies.append((anomaly_type, full_message))
        logger.error(full_message)

    @property
    def is_valid(self):
        """True when no anomaly has been recorded."""
        return not self.anomalies

    @property
    def messages(self):
        """List of human-readable anomaly messages."""
        return [message for _, message in self.anomalies]

    @staticmethod
    def _is_finite_number(value):
        try:
            return math.isfinite(float(value))
        except (TypeError, ValueError):
            return False

    def check_finite(self, name, value):
        """Verify that ``value`` is a finite real number."""
        try:
            number = float(value)
        except (TypeError, ValueError):
            self._report(
                self.NON_FINITE_VALUE,
                f"{name} must be a number, got {value!r}",
            )
            return False
        if not math.isfinite(number):
            self._report(
                self.NON_FINITE_VALUE,
                f"{name} must be finite, got {value}",
            )
            return False
        return True

    def check_non_negative(self, name, value):
        """Verify that ``value`` is finite and not negative."""
        if not self.check_finite(name, value):
            return False
        if float(value) < 0:
            self._report(
                self.NEGATIVE_VALUE,
                f"{name} must be non-negative, got {value}",
            )
            return False
        return True

    def check_range(self, name, value, low, high):
        """Verify that ``value`` lies in the closed interval [low, high]."""
        if not self.check_finite(name, value):
            return False
        number = float(value)
        if number < low or number > high:
            self._report(
                self.OUT_OF_RANGE,
                f"{name}={value} is out of the valid range [{low}, {high}]",
            )
            return False
        return True

    def check_population(self, population):
        """Verify that the total population is a positive integer of sane size."""
        if not self.check_finite("N", population):
            return False
        number = float(population)
        if number != math.floor(number):
            self._report(
                self.ABNORMAL_POPULATION,
                f"total population N must be an integer, got {population}",
            )
            return False
        if number <= 0:
            self._report(
                self.ABNORMAL_POPULATION,
                f"total population N must be positive, got {population}",
            )
            return False
        if number > 1e12:
            self._report(
                self.ABNORMAL_POPULATION,
                f"total population N={population} is unrealistically large (> 1e12)",
            )
            return False
        return True

    def check_initial_conditions(self, population, **compartments):
        """Verify initial compartment counts (non-negative, sum <= N, not all zero)."""
        ok = True
        for name, value in compartments.items():
            if not self.check_finite(name, value):
                ok = False
                continue
            if float(value) < 0:
                self._report(
                    self.ABNORMAL_INITIAL_CONDITION,
                    f"initial condition {name} must be non-negative, got {value}",
                )
                ok = False
        if not ok:
            return False

        total = sum(float(v) for v in compartments.values())
        if self._is_finite_number(population) and total > float(population):
            self._report(
                self.ABNORMAL_INITIAL_CONDITION,
                f"initial compartments sum to {total:g}, which exceeds the "
                f"population N={population}",
            )
            return False
        if total <= 0:
            self._report(
                self.ABNORMAL_INITIAL_CONDITION,
                "initial conditions contain no individuals (total must be positive)",
            )
            return False
        return True

    def check_closed_population(self, population, **compartments):
        """Verify that the initial compartments of a closed population sum exactly to N."""
        if not self._is_finite_number(population):
            return False
        total = sum(float(v) for v in compartments.values())
        if abs(total - float(population)) > 1e-9:
            self._report(
                self.ABNORMAL_INITIAL_CONDITION,
                f"initial compartments sum to {total:g}, but a closed population "
                f"requires the sum to equal N={population}",
            )
            return False
        return True

    def check_time(self, days, dt):
        """Verify the simulation length (positive integer days) and time step (0 < dt <= 1)."""
        ok = True
        if not self.check_finite("days", days):
            ok = False
        elif float(days) <= 0 or float(days) != math.floor(float(days)):
            self._report(
                self.INCORRECT_TIME_PARAMETER,
                f"simulation days must be a positive integer, got {days}",
            )
            ok = False
        if not self.check_finite("dt", dt):
            ok = False
        elif not (0 < float(dt) <= 1):
            self._report(
                self.INCORRECT_TIME_PARAMETER,
                f"time step dt must satisfy 0 < dt <= 1, got {dt}",
            )
            ok = False
        return ok

    def raise_if_invalid(self):
        """Raise ValueError describing all recorded anomalies, if any."""
        if self.anomalies:
            raise ValueError("; ".join(self.messages))
