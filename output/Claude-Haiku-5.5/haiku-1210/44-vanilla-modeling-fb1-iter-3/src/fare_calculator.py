"""Beijing Subway fare calculation.

Fare tiers (left-closed, right-open intervals, distances in meters):

* [0, 6000)         -> 3 yuan
* [6000, 12000)     -> 4 yuan
* [12000, 22000)    -> 5 yuan
* [22000, 32000)    -> 6 yuan
* [32000, ...)      -> 7 yuan, plus 1 yuan for every further 20 km
                        (32-52 km: 7 yuan, 52-72 km: 8 yuan, ...)

Fractional distances are rounded up to the next whole meter before the
tier is determined.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional, Sequence, Tuple


@dataclass(frozen=True)
class FareRule:
    """A basic fare tier.

    Attributes:
        min_distance_meters: Inclusive lower bound in meters.
        max_distance_meters: Exclusive upper bound in meters.
        fare_yuan: Fare charged in this tier, in yuan.
    """

    min_distance_meters: float
    max_distance_meters: float
    fare_yuan: int


FARE_RULES: Tuple[FareRule, ...] = (
    FareRule(0.0, 6000.0, 3),
    FareRule(6000.0, 12000.0, 4),
    FareRule(12000.0, 22000.0, 5),
    FareRule(22000.0, 32000.0, 6),
)

EXTENSION_START_METERS: float = 32000.0
EXTENSION_INTERVAL_METERS: float = 20000.0
EXTENSION_BASE_FARE: int = 7
EXTENSION_FARE_STEP: int = 1


def _validate_distance(distance: float) -> float:
    """Validate a distance value and return it as a float.

    Raises:
        TypeError: If the distance is not a real number.
        ValueError: If the distance is NaN, infinite or negative.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError(f"Distance must be a number, got {type(distance).__name__}")
    value = float(distance)
    if math.isnan(value) or math.isinf(value):
        raise ValueError("Distance must be a finite number")
    if value < 0:
        raise ValueError("Distance must be non-negative")
    return value


class FareCalculator:
    """Maps a travel distance to a fare according to the fare structure."""

    def __init__(
        self,
        rules: Sequence[FareRule] = FARE_RULES,
        extension_start_meters: float = EXTENSION_START_METERS,
        extension_interval_meters: float = EXTENSION_INTERVAL_METERS,
        extension_base_fare: int = EXTENSION_BASE_FARE,
        extension_fare_step: int = EXTENSION_FARE_STEP,
    ) -> None:
        self.rules: Tuple[FareRule, ...] = tuple(
            sorted(rules, key=lambda rule: rule.min_distance_meters)
        )
        self.extension_start_meters = extension_start_meters
        self.extension_interval_meters = extension_interval_meters
        self.extension_base_fare = extension_base_fare
        self.extension_fare_step = extension_fare_step

    def fare_for(self, distance: float) -> int:
        """Return the fare in yuan for a distance given in meters."""
        value = _validate_distance(distance)
        rounded = math.ceil(value)

        for rule in self.rules:
            if rule.min_distance_meters <= rounded < rule.max_distance_meters:
                return rule.fare_yuan

        if rounded < self.extension_start_meters:
            raise ValueError(f"No fare rule covers distance {value} m")
        blocks = int((rounded - self.extension_start_meters) // self.extension_interval_meters)
        return self.extension_base_fare + blocks * self.extension_fare_step


_DEFAULT_CALCULATOR = FareCalculator()


def Sum_money(distance: float) -> int:
    """Calculate the subway fare for a distance.

    Args:
        distance: Travel distance in meters.

    Returns:
        The fare in yuan.

    Raises:
        TypeError: If ``distance`` is not a number.
        ValueError: If ``distance`` is negative, NaN or infinite.
    """
    return _DEFAULT_CALCULATOR.fare_for(distance)


MINUTES_PER_KILOMETER: float = 1.5
MINUTES_PER_TRANSFER: float = 5.0


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate the travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        Estimated travel time in minutes (about 1.5 min per km plus 5 min
        per transfer).
    """
    value = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    return (value / 1000.0) * MINUTES_PER_KILOMETER + transfer_count * MINUTES_PER_TRANSFER
