"""Parameter and input validation utilities shared by all models and the data layer.

Anomaly categories detected:
    negative_value, out_of_range, abnormal_initial_condition,
    incorrect_time_parameter, abnormal_population
"""

from __future__ import annotations

import math
from typing import Iterable, List, Mapping, Optional, Set

ANOMALY_NEGATIVE = "negative_value"
ANOMALY_OUT_OF_RANGE = "out_of_range"
ANOMALY_INITIAL = "abnormal_initial_condition"
ANOMALY_TIME = "incorrect_time_parameter"
ANOMALY_POPULATION = "abnormal_population"


class ParameterValidator:
    """Collects human-readable error messages for model configurations.

    Each check records the anomaly category so that the number of distinct
    anomaly types detected can be reported.
    """

    def __init__(self) -> None:
        self.error_messages: List[str] = []
        self.warnings: List[str] = []
        self._anomaly_kinds: Set[str] = set()

    def reset(self) -> None:
        """Clear all recorded errors, warnings and anomaly categories."""
        self.error_messages = []
        self.warnings = []
        self._anomaly_kinds = set()

    @property
    def anomaly_types_detected(self) -> int:
        """Number of distinct anomaly categories found so far."""
        return len(self._anomaly_kinds)

    def add_error(self, kind: str, message: str) -> None:
        """Record an error of the given anomaly category."""
        self._anomaly_kinds.add(kind)
        self.error_messages.append(message)

    def _number(self, name: str, value: object) -> Optional[float]:
        """Convert a value to a finite float, recording an error if impossible."""
        if isinstance(value, bool):
            self.add_error(ANOMALY_OUT_OF_RANGE, f"{name} must be a number, got bool {value!r}")
            return None
        try:
            number = float(value)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            self.add_error(ANOMALY_OUT_OF_RANGE, f"{name} must be a number, got {value!r}")
            return None
        if not math.isfinite(number):
            self.add_error(ANOMALY_OUT_OF_RANGE, f"{name} must be finite, got {value!r}")
            return None
        return number

    def check_population(self, population: object) -> None:
        """Population must be a positive integer."""
        n = self._number("population N", population)
        if n is None:
            return
        if n <= 0:
            self.add_error(ANOMALY_POPULATION, f"population N must be positive, got {population}")
        elif n != int(n):
            self.add_error(ANOMALY_POPULATION, f"population N must be an integer, got {population}")

    def check_rate(self, name: str, value: object, upper: Optional[float] = None) -> None:
        """Rates must be non-negative and, if given, not above `upper`."""
        v = self._number(name, value)
        if v is None:
            return
        if v < 0:
            self.add_error(ANOMALY_NEGATIVE, f"{name} must be non-negative, got {value}")
        elif upper is not None and v > upper:
            self.add_error(ANOMALY_OUT_OF_RANGE, f"{name}={value} is out of range [0, {upper}]")

    def check_positive(self, name: str, value: object) -> None:
        """Value must be strictly positive."""
        v = self._number(name, value)
        if v is not None and v <= 0:
            self.add_error(ANOMALY_OUT_OF_RANGE, f"{name} must be positive, got {value}")

    def check_positive_int(self, name: str, value: object) -> None:
        """Value must be a strictly positive integer."""
        v = self._number(name, value)
        if v is None:
            return
        if v <= 0 or v != int(v):
            self.add_error(ANOMALY_OUT_OF_RANGE, f"{name} must be a positive integer, got {value}")

    def check_compartments(self, population: object, compartments: Mapping[str, object]) -> None:
        """Initial compartment counts must be non-negative and sum to the population."""
        total = 0.0
        valid = True
        for name, value in compartments.items():
            v = self._number(f"initial {name}", value)
            if v is None:
                valid = False
                continue
            if v < 0:
                self.add_error(ANOMALY_NEGATIVE, f"initial {name} must be non-negative, got {value}")
                valid = False
            total += v
        n = self._number("population N", population)
        if n is not None and valid and abs(total - n) > 1e-6 * max(1.0, abs(n)):
            self.add_error(
                ANOMALY_INITIAL,
                f"initial compartment values sum to {total:g}, which does not equal N={n:g}",
            )

    def check_time(self, days: object, dt: object) -> None:
        """Simulation length must be a positive integer and dt in (0, 1]."""
        d = self._number("simulation days", days)
        if d is not None and (d <= 0 or d != int(d)):
            self.add_error(ANOMALY_TIME, f"simulation days must be a positive integer, got {days}")
        t = self._number("time step dt", dt)
        if t is not None and not (0 < t <= 1):
            self.add_error(ANOMALY_TIME, f"time step dt must satisfy 0 < dt <= 1, got {dt}")

    def validate_config(
        self,
        cfg: Mapping[str, object],
        rate_bounds: Mapping[str, Optional[float]],
        compartments: Iterable[str] = (),
        population_key: Optional[str] = "N",
        check_time: bool = True,
    ) -> List[str]:
        """Generic validation driver. Returns the list of error messages."""
        self.reset()
        if population_key is not None:
            self.check_population(cfg[population_key])
        for name, upper in rate_bounds.items():
            self.check_rate(name, cfg[name], upper)
        comp_names = list(compartments)
        if comp_names and population_key is not None:
            self.check_compartments(cfg[population_key], {k: cfg[k] for k in comp_names})
        if check_time:
            self.check_time(cfg["days"], cfg["dt"])
        return list(self.error_messages)

    def validate_sir(self, cfg: Mapping[str, object]) -> List[str]:
        """Validate an SIR configuration, including the gamma=0 edge case."""
        errors = self.validate_config(cfg, {"beta": 1.0, "gamma": 1.0}, ("S0", "I0", "R0"))
        if not errors and cfg["gamma"] == 0:
            self.warnings.append(
                "gamma=0: no recovery, the SIR model reduces to the SI model; "
                "R0 = beta/gamma is infinite and reported as inf"
            )
        return errors


def raise_on_errors(model_name: str, errors: List[str]) -> None:
    """Raise ValueError listing all validation errors, if any."""
    if errors:
        raise ValueError(f"Invalid {model_name} parameters: " + "; ".join(errors))
