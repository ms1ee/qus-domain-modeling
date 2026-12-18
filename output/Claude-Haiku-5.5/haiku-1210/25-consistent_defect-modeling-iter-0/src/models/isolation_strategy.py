"""Isolation strategy configuration for the spatial model."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from validation import ParameterValidator, raise_on_errors


@dataclass
class IsolationStrategy:
    """Isolation policy: per-day isolation rates for exposed/infectious people and duration."""

    name: str
    exposed_isolation_rate: float
    infectious_isolation_rate: float
    duration_days: int

    def validate(self) -> None:
        """Raise ValueError if the strategy is inconsistent."""
        params = {
            "exposed_isolation_rate": self.exposed_isolation_rate,
            "infectious_isolation_rate": self.infectious_isolation_rate,
        }
        errors = ParameterValidator().validate(
            params,
            rates=("exposed_isolation_rate", "infectious_isolation_rate"),
            population_key=None,
            time_keys=None,
        )
        if not isinstance(self.duration_days, int) or self.duration_days <= 0:
            from validation import ValidationError

            errors.append(
                ValidationError(
                    "duration_days",
                    "INVALID_TIME_PARAMETER",
                    f"isolation duration must be a positive integer, got {self.duration_days!r}",
                )
            )
        raise_on_errors(errors)

    def to_dict(self) -> dict:
        """Return a plain dictionary representation."""
        return asdict(self)


def standard_strategies(duration_days: int = 14) -> list[IsolationStrategy]:
    """PRD isolation configurations: none, exposed only, infectious only, combined."""
    return [
        IsolationStrategy("no_isolation", 0.0, 0.0, duration_days),
        IsolationStrategy("exposed_isolation", 1.0 / 5.0, 0.0, duration_days),
        IsolationStrategy("infectious_isolation", 0.0, 1.0 / 3.0, duration_days),
        IsolationStrategy("combined_isolation", 1.0 / 5.0, 1.0 / 3.0, duration_days),
    ]
