"""Parameter validation shared by all epidemic models.

Every check raises :class:`ValidationError` (a subclass of ``ValueError``)
whose message names the offending parameter. This gives clear error prompts
instead of crashes such as division by zero.
"""

import math
import numbers

MAX_DAYS = 100000


class ValidationError(ValueError):
    """Raised when a model parameter or initial condition is invalid."""

    def __init__(self, parameter_name, message):
        self.parameter_name = parameter_name
        self.message = message
        super().__init__(f"Invalid parameter '{parameter_name}': {message}")


class ParameterValidator:
    """Reusable checks for model parameters.

    Detected anomaly types: non-numeric or non-finite values, negative values,
    out-of-range rates, abnormal initial conditions (compartments that do not
    sum to N or exceed N), abnormal population values, and incorrect time
    parameters (non-positive days, dt outside (0, 1], non-integer steps/day).
    """

    validator_name = "EpidemicParameterValidator"

    @staticmethod
    def as_float(name, value):
        """Return ``value`` as a finite float or raise ValidationError."""
        if isinstance(value, bool) or not isinstance(value, numbers.Real):
            raise ValidationError(name, f"must be a real number, got {value!r}")
        number = float(value)
        if not math.isfinite(number):
            raise ValidationError(name, f"must be a finite number, got {number}")
        return number

    def non_negative(self, name, value):
        """Check that the value is >= 0."""
        number = self.as_float(name, value)
        if number < 0:
            raise ValidationError(name, f"must not be negative, got {number}")
        return number

    def positive(self, name, value):
        """Check that the value is > 0."""
        number = self.as_float(name, value)
        if number <= 0:
            raise ValidationError(name, f"must be greater than zero, got {number}")
        return number

    def rate_in_range(self, name, value, upper):
        """Check that 0 <= value <= upper."""
        number = self.non_negative(name, value)
        if number > upper:
            raise ValidationError(name, f"out of range [0, {upper}], got {number}")
        return number

    def positive_integer(self, name, value):
        """Check that the value is an integer > 0 and return it as int."""
        number = self.as_float(name, value)
        if not number.is_integer() or number <= 0:
            raise ValidationError(name, f"must be a positive integer, got {value!r}")
        return int(number)

    def non_negative_integer(self, name, value):
        """Check that the value is an integer >= 0 and return it as int."""
        number = self.as_float(name, value)
        if not number.is_integer() or number < 0:
            raise ValidationError(name, f"must be a non-negative integer, got {value!r}")
        return int(number)

    def time_parameters(self, days, dt):
        """Validate the simulation length and step size.

        Returns (days, dt, steps_per_day).
        """
        day_count = self.positive_integer("days", days)
        if day_count > MAX_DAYS:
            raise ValidationError("days", f"exceeds the maximum of {MAX_DAYS}")
        step = self.as_float("dt", dt)
        if not 0.0 < step <= 1.0:
            raise ValidationError("dt", f"time step must satisfy 0 < dt <= 1, got {step}")
        steps = 1.0 / step
        if abs(steps - round(steps)) > 1e-9:
            raise ValidationError(
                "dt", f"1/dt must be an integer number of sub-steps per day, got dt={step}"
            )
        return day_count, step, int(round(steps))

    def population(self, total_population, compartments):
        """Validate N and the initial compartment sizes.

        Returns N as an int. Raises ValidationError when N is not a positive
        integer, a compartment is negative or larger than N, or the
        compartments do not add up to N.
        """
        population = self.positive_integer("N", total_population)
        total = 0.0
        for name, value in compartments.items():
            amount = self.non_negative(name, value)
            if amount > population:
                raise ValidationError(name, f"exceeds total population N={population}")
            total += amount
        if abs(total - population) > 1e-6 * max(1, population):
            raise ValidationError(
                "initial_conditions",
                f"compartments sum to {total:g}, which does not equal N={population}",
            )
        return population
