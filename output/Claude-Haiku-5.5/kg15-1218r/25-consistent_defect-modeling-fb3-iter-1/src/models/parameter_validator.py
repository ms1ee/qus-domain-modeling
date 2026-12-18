"""Parameter validation shared by all compartmental models.

Six families of parameter anomalies are detected:
    1. non-numeric or non-finite values,
    2. abnormal population (non-positive or non-integer N),
    3. negative rates or negative initial counts,
    4. abnormal initial conditions (compartments do not sum to N),
    5. incorrect time parameters (days must be a positive integer, dt positive and not larger than days),
    6. out-of-range parameters (dt outside (0, 1] day, rates above the plausible limit,
       or a time step so small that the simulation would need more than MAX_STEPS steps).
"""

import math
import numbers


def is_real(value):
    """Return True for finite real numbers (booleans are rejected)."""
    return (not isinstance(value, bool)
            and isinstance(value, numbers.Real)
            and math.isfinite(value))


class Parameter:
    """A named model parameter together with its admissible range."""

    def __init__(self, name, value, min_value=None, max_value=None):
        self.name = name
        self.value = value
        self.minValue = min_value
        self.maxValue = max_value

    def check(self):
        """Return an error message when the value is out of range, otherwise None."""
        if not is_real(self.value):
            return f"{self.name} must be a finite real number, got {self.value!r}"
        if self.minValue is not None and self.value < self.minValue:
            return f"out-of-range parameter {self.name}={self.value}: value is out of range, minimum is {self.minValue}"
        if self.maxValue is not None and self.value > self.maxValue:
            return f"out-of-range parameter {self.name}={self.value}: value is out of range, maximum is {self.maxValue}"
        return None


class ParameterValidator:
    """Detects parameter anomalies and reports them as readable messages."""

    ANOMALY_RULE_COUNT = 6
    MAX_RATE = 1000.0
    MAX_STEPS = 1_000_000

    def __init__(self):
        self.anomalyRuleCount = self.ANOMALY_RULE_COUNT
        self.errorMessage = ""

    def validate(self, model_name, population, rates, initial, days, dt):
        """Validate a compartmental model configuration.

        Parameters
        ----------
        model_name : str, used only for context in messages
        population : total population N
        rates : dict of rate name -> value (must be non-negative)
        initial : dict of compartment name -> initial count
        days : simulation length in days
        dt : time step in days

        Returns
        -------
        list of error messages (empty when the configuration is valid)
        """
        errors = []
        scalars = [("N", population), ("days", days), ("dt", dt)]
        scalars.extend(rates.items())
        scalars.extend(initial.items())

        # Rule 1: non-numeric or non-finite values
        for name, value in scalars:
            if not is_real(value):
                errors.append(f"{name} must be a finite real number, got {value!r}")
        if errors:
            return self._finish(errors)

        # Rule 2: abnormal population
        if population <= 0 or population != int(population):
            errors.append(f"abnormal population N={population}: must be a positive integer")

        # Rule 3: negative values
        for name, value in rates.items():
            if value < 0:
                errors.append(f"negative parameter {name}={value}: rates must be non-negative")
        for name, value in initial.items():
            if value < 0:
                errors.append(f"negative initial condition {name}0={value}")

        # Rule 4: abnormal initial conditions
        total = sum(initial.values())
        if population > 0 and abs(total - population) > 1e-6 * max(1.0, population):
            errors.append(
                f"abnormal initial conditions: sum of {', '.join(initial)} = {total} "
                f"differs from N={population}")

        # Rule 5: incorrect time parameters
        if days <= 0 or days != int(days):
            errors.append(f"incorrect time parameter days={days}: must be a positive integer")
        if dt <= 0:
            errors.append(f"incorrect time parameter dt={dt}: must be positive")
        elif days > 0 and dt > days:
            errors.append(f"incorrect time parameter dt={dt}: larger than simulation length {days}")

        # Rule 6: out-of-range parameters
        if dt > 0:
            message = Parameter("dt", dt, max_value=1.0).check()
            if message:
                errors.append(message)
            if days > 0 and float(days) / float(dt) > self.MAX_STEPS:
                errors.append(
                    f"out-of-range time step dt={dt}: {float(days) / float(dt):.0f} steps "
                    f"exceeds the limit of {self.MAX_STEPS} (value out of range)")
        for name, value in rates.items():
            if value > self.MAX_RATE:
                errors.append(f"out-of-range parameter {name}={value}: value is out of range, "
                              f"exceeds {self.MAX_RATE}")

        return self._finish(errors)

    def _finish(self, errors):
        self.errorMessage = "; ".join(errors)
        return errors

    @staticmethod
    def raise_if_invalid(model_name, errors):
        """Raise ValueError with all collected messages when errors is not empty."""
        if errors:
            raise ValueError(f"Invalid {model_name} model parameters: " + "; ".join(errors))
