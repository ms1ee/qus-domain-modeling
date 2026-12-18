"""Fare and travel time calculation for the Beijing Subway.

Fare tiers use the left-closed, right-open rule (distance in meters, after
rounding up to whole meters): a boundary value enters the next higher tier.

    0     <= d < 6000     -> 3 yuan
    6000  <= d < 12000    -> 4 yuan
    12000 <= d < 22000    -> 5 yuan
    22000 <= d < 32000    -> 6 yuan
    d >= 32000            -> 7 yuan + 1 yuan for every further 20 km,
                             i.e. 7 + (d - 32000) // 20000

So 6000 m -> 4 yuan, 12000 m -> 5 yuan, 22000 m -> 6 yuan, 32000 m -> 7 yuan.
"""

import math

EXTENDED_START_METERS = 32000
EXTENDED_STEP_METERS = 20000
EXTENDED_BASE_FARE = 7

ESTIMATED_MINUTES_PER_KM = 1.5
ESTIMATED_MINUTES_PER_TRANSFER = 5.0


def _validate_non_negative_number(value, name):
    """Raise TypeError/ValueError if value is not a finite, non-negative number."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be a number, got {type(value).__name__}")
    if math.isnan(value) or math.isinf(value):
        raise ValueError(f"{name} must be a finite number")
    if value < 0:
        raise ValueError(f"{name} must be non-negative")


def Sum_money(distance):
    """Return the subway fare in yuan for a travel distance in meters.

    Fractional distances are rounded up to the next whole meter before the
    tier lookup, so the result always reflects the ceiling of the distance.

    Args:
        distance: Travel distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative, NaN or infinite.
    """
    _validate_non_negative_number(distance, "distance")
    meters = math.ceil(distance)
    if meters < 6000:
        return 3
    if meters < 12000:
        return 4
    if meters < 22000:
        return 5
    if meters < 32000:
        return 6
    return EXTENDED_BASE_FARE + (meters - EXTENDED_START_METERS) // EXTENDED_STEP_METERS


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of transfers.

    Returns:
        float: Estimated time in minutes (about 1.5 min per km plus 5 min per transfer).
    """
    _validate_non_negative_number(distance, "distance")
    _validate_non_negative_number(transfer_count, "transfer_count")
    kilometers = distance / 1000.0
    return kilometers * ESTIMATED_MINUTES_PER_KM + transfer_count * ESTIMATED_MINUTES_PER_TRANSFER
