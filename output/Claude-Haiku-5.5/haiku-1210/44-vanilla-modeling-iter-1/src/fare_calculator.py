"""Beijing Subway fare calculation and travel time estimation.

Fare structure (distances in meters, intervals are left-closed, right-open):
    [0, 6000)          3 yuan
    [6000, 12000)      4 yuan
    [12000, 22000)     5 yuan
    [22000, 32000)     6 yuan
    [32000, ...)       7 yuan, plus 1 yuan for every further 20 km
Fractional distances are rounded up to the next whole meter before lookup.
"""

import math
from dataclasses import dataclass

MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


@dataclass(frozen=True)
class FareTier:
    """A fixed-fare distance interval (left-closed, right-open)."""

    min_distance_meters: float
    max_distance_meters: float
    fare_yuan: int


FARE_TIERS = (
    FareTier(0, 6000, 3),
    FareTier(6000, 12000, 4),
    FareTier(12000, 22000, 5),
    FareTier(22000, 32000, 6),
)

EXTENDED_START_METERS = 32000.0
EXTENDED_BASE_FARE_YUAN = 7
EXTENDED_INCREMENT_METERS = 20000.0


@dataclass(frozen=True)
class FareResult:
    """The fare computed for a distance."""

    amount_yuan: int
    distance_meters: float


def _normalize_distance(distance) -> int:
    """Validate a distance in meters and round it up to a whole meter.

    Raises:
        TypeError: If the distance is not a number.
        ValueError: If the distance is negative, NaN or infinite.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError(f"Distance must be a number, got {type(distance).__name__}")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("Distance must be a finite number")
    if distance < 0:
        raise ValueError("Distance must not be negative")
    return math.ceil(distance)


def Sum_money(distance) -> int:
    """Return the fare in yuan for a travel distance given in meters.

    Fractional distances are rounded up (ceiling). Boundary values belong to
    the next higher tier, e.g. 6000 m costs 4 yuan and 32000 m costs 7 yuan.

    Args:
        distance: Travel distance in meters.

    Returns:
        The fare in whole yuan.

    Raises:
        TypeError: If ``distance`` is not numeric.
        ValueError: If ``distance`` is negative or not finite.
    """
    meters = _normalize_distance(distance)
    for tier in FARE_TIERS:
        if tier.min_distance_meters <= meters < tier.max_distance_meters:
            return tier.fare_yuan
    extra = meters - EXTENDED_START_METERS
    return EXTENDED_BASE_FARE_YUAN + int(extra // EXTENDED_INCREMENT_METERS)


class FareCalculator:
    """Object wrapper around ``Sum_money`` returning ``FareResult`` records."""

    rounding_rule = "ceil"

    def calculate(self, distance) -> FareResult:
        """Compute the fare for ``distance`` (meters)."""
        return FareResult(amount_yuan=Sum_money(distance), distance_meters=float(distance))


def calculate_estimated_time(distance, transfer_count) -> float:
    """Estimate travel time in minutes.

    Uses about 1.5 minutes per kilometer plus about 5 minutes per transfer.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of line transfers.

    Returns:
        Estimated time in minutes.

    Raises:
        ValueError: If the distance or transfer count is negative.
    """
    if distance < 0:
        raise ValueError("Distance must not be negative")
    if transfer_count < 0:
        raise ValueError("Transfer count must not be negative")
    return (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
