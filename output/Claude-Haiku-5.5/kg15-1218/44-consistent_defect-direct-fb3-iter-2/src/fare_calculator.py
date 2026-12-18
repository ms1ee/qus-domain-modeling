"""Fare calculation for the Beijing Subway.

Fare tiers (distance in meters). Every boundary follows the PRD's
left-closed, right-open rule: a distance exactly equal to a boundary is
charged at the next higher tier.
    [0, 6000)          : 3 yuan
    [6000, 12000)      : 4 yuan
    [12000, 22000)     : 5 yuan
    [22000, 32000)     : 6 yuan
    [32000, 52000)     : 7 yuan   (extended tier: +1 yuan per 20 km beyond 32 km)
    [52000, 72000)     : 8 yuan
    ...
Fractional distances are rounded up (ceiling) to the next whole meter.
"""

import math

BASIC_FARE_YUAN = 3
EXTENDED_START_METERS = 32000
EXTENDED_STEP_METERS = 20000
EXTENDED_BASE_FARE_YUAN = 7
EXTENDED_STEP_FARE_YUAN = 1
MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


class FareCalculationError(ValueError):
    """Raised when a fare or time estimate cannot be computed."""


def _normalize_distance(distance):
    """Validate a distance value and round it up to whole meters.

    Raises:
        TypeError: if the distance is not a number.
        FareCalculationError: if the distance is NaN, infinite or negative.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError(f"Distance must be a number, got {type(distance).__name__}")
    if math.isnan(distance) or math.isinf(distance):
        raise FareCalculationError("Distance must be a finite number")
    if distance < 0:
        raise FareCalculationError("Distance cannot be negative")
    return int(math.ceil(distance))


def Sum_money(distance):
    """Calculate the subway fare for a travel distance.

    Args:
        distance: travel distance in meters (fractions are rounded up).

    Returns:
        int: fare in yuan.
    """
    meters = _normalize_distance(distance)
    if meters < 6000:
        return 3
    if meters < 12000:
        return 4
    if meters < 22000:
        return 5
    if meters < EXTENDED_START_METERS:
        return 6
    # Extended tier: 7 yuan for [32000, 52000), then +1 yuan per 20 km.
    steps = (meters - EXTENDED_START_METERS) // EXTENDED_STEP_METERS
    return EXTENDED_BASE_FARE_YUAN + steps * EXTENDED_STEP_FARE_YUAN


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Approximately 1.5 minutes per kilometer plus about 5 minutes per transfer.

    Args:
        distance: travel distance in meters.
        transfer_count: number of transfers.

    Returns:
        float: estimated travel time in minutes.

    Raises:
        FareCalculationError: if the inputs are invalid.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise FareCalculationError("Distance must be a number")
    if distance < 0:
        raise FareCalculationError("Distance cannot be negative")
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise FareCalculationError("Transfer count must be an integer")
    if transfer_count < 0:
        raise FareCalculationError("Transfer count cannot be negative")
    return float(distance / 1000.0 * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER)
