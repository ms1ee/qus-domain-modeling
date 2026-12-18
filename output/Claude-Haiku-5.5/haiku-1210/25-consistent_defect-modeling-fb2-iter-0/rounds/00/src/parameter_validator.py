"""Parameter validation for epidemic models.

The validator detects several classes of parameter anomalies and records a
human-readable message for each one, so that bad input produces clear error
prompts instead of crashes (for example division by zero).
"""

import math
import numbers
from typing import Any, Dict, List, Set

ANOMALY_NEGATIVE = "negative_value"
ANOMALY_OUT_OF_RANGE = "out_of_range"
ANOMALY_INITIAL = "abnormal_initial_condition"
ANOMALY_TIME = "incorrect_time_parameter"
ANOMALY_POPULATION = "abnormal_population"

NUMERIC_FIELDS = ("N", "beta", "gamma", "S0", "I0", "R0", "dt")
BETA_UPPER_LIMIT = 10.0
GAMMA_UPPER_LIMIT = 1.0
DT_UPPER_LIMIT = 1.0


def is_finite_number(value: Any) -> bool:
    """Return True if value is a finite real number (bools are rejected)."""
    return (isinstance(value, numbers.Real)
            and not isinstance(value, bool)
            and math.isfinite(value))


def is_positive_integer(value: Any) -> bool:
    """Return True if value is an integer strictly greater than zero."""
    return (isinstance(value, numbers.Integral)
            and not isinstance(value, bool)
            and value > 0)


class ParameterValidator:
    """Checks SIR parameters and collects anomaly messages."""

    def __init__(self) -> None:
        self.errorMessages: List[str] = []
        self.warnings: List[str] = []
        self.anomalyTypeCount: int = 0
        self._kinds: Set[str] = set()

    def reset(self) -> None:
        """Clear all previously collected messages."""
        self.errorMessages = []
        self.warnings = []
        self.anomalyTypeCount = 0
        self._kinds = set()

    def _record(self, kind: str, message: str) -> None:
        """Store an error message and update the count of anomaly types."""
        self._kinds.add(kind)
        self.errorMessages.append(message)
        self.anomalyTypeCount = len(self._kinds)

    def validate_sir(self, cfg: Dict[str, Any]) -> bool:
        """Validate an SIR configuration dictionary.

        Returns True when no anomaly was found. Warnings (e.g. gamma=0,
        which is valid and reduces SIR to SI) are kept in ``warnings``.
        """
        self.reset()
        numeric = True
        for name in NUMERIC_FIELDS:
            value = cfg.get(name)
            if not is_finite_number(value):
                numeric = False
                self._record(ANOMALY_OUT_OF_RANGE,
                             f"parameter '{name}' must be a finite number, got {value!r}")

        days = cfg.get("days")
        if not is_positive_integer(days):
            self._record(ANOMALY_TIME,
                         f"simulation days must be a positive integer, got {days!r}")

        if not numeric:
            return False

        n_pop = float(cfg["N"])
        beta = float(cfg["beta"])
        gamma = float(cfg["gamma"])
        dt = float(cfg["dt"])

        if n_pop <= 0:
            self._record(ANOMALY_POPULATION,
                         f"total population N must be positive, got {n_pop:g}")

        if beta < 0:
            self._record(ANOMALY_NEGATIVE,
                         f"transmission rate beta must be non-negative, got {beta:g}")
        elif beta > BETA_UPPER_LIMIT:
            self._record(ANOMALY_OUT_OF_RANGE,
                         f"transmission rate beta={beta:g} is out of range (<= {BETA_UPPER_LIMIT:g})")

        if gamma < 0:
            self._record(ANOMALY_NEGATIVE,
                         f"recovery rate gamma must be non-negative, got {gamma:g}")
        elif gamma > GAMMA_UPPER_LIMIT:
            self._record(ANOMALY_OUT_OF_RANGE,
                         f"recovery rate gamma={gamma:g} is out of range (<= {GAMMA_UPPER_LIMIT:g})")
        elif gamma == 0:
            self.warnings.append("gamma=0: no recovery; the SIR model reduces to the SI model "
                                 "and R0 is infinite when beta > 0")

        if dt <= 0 or dt > DT_UPPER_LIMIT:
            self._record(ANOMALY_TIME,
                         f"time step dt must satisfy 0 < dt <= 1 day, got {dt:g}")

        initial = {"S0": float(cfg["S0"]), "I0": float(cfg["I0"]), "R0": float(cfg["R0"])}
        negatives = [name for name, value in initial.items() if value < 0]
        for name in negatives:
            self._record(ANOMALY_NEGATIVE,
                         f"initial count {name} must be non-negative, got {initial[name]:g}")

        if not negatives and n_pop > 0:
            total = sum(initial.values())
            if abs(total - n_pop) > 1e-6 * max(1.0, n_pop):
                self._record(ANOMALY_INITIAL,
                             f"S0+I0+R0 = {total:g} does not equal population N = {n_pop:g}")

        return not self.errorMessages
