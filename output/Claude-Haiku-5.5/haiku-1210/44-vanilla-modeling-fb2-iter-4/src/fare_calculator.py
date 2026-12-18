"""Fare calculation following the Beijing Subway fare structure.

Intervals are left-closed and right-open: a distance equal to a boundary
falls into the next higher tier. Fractional distances are rounded up
(ceiling) to whole meters before lookup.
"""

import math

# (lower bound inclusive, upper bound exclusive, fare in yuan) in meters.
FARE_TIERS = (
    (0, 6000, 3),
    (6000, 12000, 4),
    (12000, 22000, 5),
    (22000, 32000, 6),
)
EXTENDED_TIER_START_METERS = 32000
EXTENDED_STEP_METERS = 20000
EXTENDED_BASE_FARE_YUAN = 7

MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def _validate_distance(distance):
    """Raise TypeError/ValueError if the distance is not a finite non-negative number."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must be non-negative")


def Sum_money(distance):
    """Return the subway fare in yuan for a travel distance in meters.

    Examples:
        Sum_money(5000) -> 3
        Sum_money(6000) -> 4
        Sum_money(32000) -> 7
        Sum_money(52000) -> 8
    """
    _validate_distance(distance)
    meters = math.ceil(distance)
    for lower, upper, fare in FARE_TIERS:
        if lower <= meters < upper:
            return fare
    steps = (meters - EXTENDED_TIER_START_METERS) // EXTENDED_STEP_METERS
    return EXTENDED_BASE_FARE_YUAN + int(steps)


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of transfers.

    Returns:
        Estimated time in minutes (about 1.5 min/km plus 5 min per transfer).
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    return (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
