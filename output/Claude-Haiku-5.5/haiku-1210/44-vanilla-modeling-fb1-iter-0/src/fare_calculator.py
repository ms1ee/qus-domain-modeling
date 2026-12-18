"""Fare calculation for the Beijing Subway.

Fare structure:
    0 - 6 km      : 3 yuan
    6 - 12 km     : 4 yuan
    12 - 22 km    : 5 yuan
    22 - 32 km    : 6 yuan
    >= 32 km      : 7 yuan, plus 1 yuan for every additional 20 km

Intervals are left-closed and right-open, so a distance exactly on a
boundary is charged at the next higher tier (e.g. 6 km -> 4 yuan).
Fractional distances are rounded up (ceiling) to whole meters before
the tier is determined.
"""

import math
from dataclasses import dataclass

MINUTES_PER_KM = 1.5          # estimated riding time per kilometer
MINUTES_PER_TRANSFER = 5.0    # estimated extra time per transfer


@dataclass(frozen=True)
class FareRule:
    """One fare tier.

    Attributes:
        min_distance_km: Lower bound (inclusive) of the tier in kilometers.
        max_distance_km: Upper bound (exclusive) of the tier; ``math.inf`` for the extended tier.
        fare_yuan: Fare charged for the tier (base fare for the extended tier).
        increment_km: Length of each additional fare step (0 for flat tiers).
    """

    min_distance_km: float
    max_distance_km: float
    fare_yuan: int
    increment_km: int


FARE_RULES = (
    FareRule(0.0, 6.0, 3, 0),
    FareRule(6.0, 12.0, 4, 0),
    FareRule(12.0, 22.0, 5, 0),
    FareRule(22.0, 32.0, 6, 0),
    FareRule(32.0, math.inf, 7, 20),
)


@dataclass(frozen=True)
class FareResult:
    """Result of a fare calculation.

    Attributes:
        fare_yuan: Fare in yuan.
        calculated_distance_km: Distance (rounded up to whole meters) used for pricing, in km.
    """

    fare_yuan: int
    calculated_distance_km: float


def _validate_distance(distance) -> float:
    """Validate a distance in meters and return it as a float."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("Distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("Distance must be a finite number")
    if distance < 0:
        raise ValueError("Distance must not be negative")
    return float(distance)


def _ceil_meters(distance) -> int:
    """Round a distance in meters up to a whole number of meters."""
    return int(math.ceil(_validate_distance(distance)))


def Sum_money(distance) -> int:
    """Return the subway fare in yuan for a travel distance given in meters.

    Args:
        distance: Travel distance in meters (fractions are rounded up).

    Returns:
        The fare in yuan as an integer.

    Raises:
        TypeError: If ``distance`` is not numeric.
        ValueError: If ``distance`` is negative, NaN or infinite.
    """
    meters = _ceil_meters(distance)

    # Flat tiers: left-closed, right-open intervals.
    for rule in FARE_RULES[:-1]:
        if rule.min_distance_km * 1000 <= meters < rule.max_distance_km * 1000:
            return rule.fare_yuan

    # Extended tier (>= 32 km): +1 yuan for every 20 km beyond 32 km.
    extended = FARE_RULES[-1]
    start_m = extended.min_distance_km * 1000
    step_m = extended.increment_km * 1000
    steps = int((meters - start_m) // step_m)
    return extended.fare_yuan + steps


def calculate_fare_result(distance) -> FareResult:
    """Return a ``FareResult`` (fare plus the pricing distance) for a distance in meters."""
    meters = _ceil_meters(distance)
    return FareResult(fare_yuan=Sum_money(meters), calculated_distance_km=meters / 1000.0)


def calculate_estimated_time(distance, transfer_count) -> float:
    """Estimate travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        Estimated time in minutes (about 1.5 minutes per km plus 5 minutes per transfer).
    """
    km = _validate_distance(distance) / 1000.0
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    return km * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
