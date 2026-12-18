"""Fare and travel-time calculation for the Beijing Subway.

Fare structure (left-closed, right-open intervals, distances in meters):
    [0, 6000)            -> 3 yuan
    [6000, 12000)        -> 4 yuan
    [12000, 22000)       -> 5 yuan
    [22000, 32000)       -> 6 yuan
    32000 exactly        -> 6 yuan (special boundary case from the PRD)
    (32000, 52000)       -> 7 yuan
    [52000, 72000)       -> 8 yuan
    [72000, 92000)       -> 9 yuan, and so on: +1 yuan per further 20 km,
                            with each boundary belonging to the higher tier.

Fractional distances are rounded up to the next whole meter before the
tier lookup, so a distance of 5999.2 m is charged as 6000 m.
"""

import math


# (lower bound inclusive, upper bound exclusive, fare in yuan)
BASE_FARE_TIERS = (
    (0, 6000, 3),
    (6000, 12000, 4),
    (12000, 22000, 5),
    (22000, 32000, 6),
)
EXTENDED_THRESHOLD_METERS = 32000
EXTENDED_STEP_METERS = 20000
EXTENDED_BASE_FARE = 6

MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


class FareCalculationError(ValueError):
    """Raised when a fare or time cannot be calculated from the given input."""


def _normalize_distance(distance):
    """Validate a distance in meters and round it up to a whole meter."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise FareCalculationError("Distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise FareCalculationError("Distance must be a finite number")
    if distance < 0:
        raise FareCalculationError("Distance must not be negative")
    return math.ceil(distance)


def Sum_money(distance):
    """Calculate the subway fare for a travelled distance.

    Args:
        distance: Travelled distance in meters (fractions are rounded up).

    Returns:
        int: Fare in yuan.

    Raises:
        FareCalculationError: If the distance is invalid.
    """
    meters = _normalize_distance(distance)
    for lower, upper, fare in BASE_FARE_TIERS:
        if lower <= meters < upper:
            return fare
    if meters == EXTENDED_THRESHOLD_METERS:
        return EXTENDED_BASE_FARE
    # Extended tier: each full 20 km beyond 32 km adds 1 yuan, and a boundary
    # value such as 52000 m belongs to the higher tier (left-closed rule).
    extra_steps = (meters - EXTENDED_THRESHOLD_METERS) // EXTENDED_STEP_METERS
    return EXTENDED_BASE_FARE + 1 + extra_steps


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Uses about 1.5 minutes per kilometer plus about 5 minutes per transfer.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line transfers.

    Returns:
        float: Estimated travel time in minutes.

    Raises:
        FareCalculationError: If the inputs are invalid.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise FareCalculationError("Distance must be a number of meters")
    if distance < 0:
        raise FareCalculationError("Distance must not be negative")
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise FareCalculationError("Transfer count must be an integer")
    if transfer_count < 0:
        raise FareCalculationError("Transfer count must not be negative")
    return (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
