"""Fare calculation and travel time estimation for Beijing Subway.

Fare structure (distances in meters, rounded up to a whole meter first).
Intervals are left-closed and right-open, so a boundary value belongs to the
next higher price tier:
    [0, 6000) m:        3 yuan
    [6000, 12000) m:    4 yuan
    [12000, 22000) m:   5 yuan
    [22000, 32000) m:   6 yuan
    [32000, 52000) m:   7 yuan   (extended tier: +1 yuan per 20 km)
    [52000, 72000) m:   8 yuan
    ...
"""
import math

MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0

EXTENSION_START_METERS = 32000
EXTENSION_BASE_FARE = 7
EXTENSION_STEP_METERS = 20000


def Sum_money(distance):
    """Compute the subway fare for a travelled distance.

    Args:
        distance: Distance in meters (fractional values are rounded up).

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative or not finite.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be finite")
    if distance < 0:
        raise ValueError("distance must be non-negative")

    meters = math.ceil(distance)
    if meters < 6000:
        return 3
    if meters < 12000:
        return 4
    if meters < 22000:
        return 5
    if meters < EXTENSION_START_METERS:
        return 6
    steps = (meters - EXTENSION_START_METERS) // EXTENSION_STEP_METERS
    return EXTENSION_BASE_FARE + steps


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Distance in meters.
        transfer_count: Number of transfers.

    Returns:
        float: Estimated minutes (about 1.5 min per km plus 5 min per transfer).
    """
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    return (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
