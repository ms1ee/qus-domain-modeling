"""Fare calculation based on the Beijing Subway fare structure.

Boundary rule (left-closed, right-open): a distance exactly at a tier boundary
is charged at the next higher tier. Fractional meters are rounded up first.

    [0, 6000)              -> 3 yuan
    [6000, 12000)          -> 4 yuan
    [12000, 22000)         -> 5 yuan
    [22000, 32000)         -> 6 yuan
    [32000, 52000)         -> 7 yuan   (extended tier, +1 yuan per 20 km)
    [52000, 72000)         -> 8 yuan
    ...
"""

import math

EXTENDED_START_M = 32000
EXTENDED_STEP_M = 20000
EXTENDED_BASE_FARE = 7


def Sum_money(distance):
    """Calculate the subway fare for a travel distance.

    Args:
        distance: Travel distance in meters (int or float). Fractional meters are
            rounded up before the tier lookup.

    Returns:
        int: Fare in yuan.

    Raises:
        ValueError: If the distance is not a finite non-negative number.
    """
    try:
        meters = math.ceil(float(distance))
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"Invalid distance: {distance!r}") from exc
    if meters < 0:
        raise ValueError("Distance must not be negative")

    if meters < 6000:
        return 3
    if meters < 12000:
        return 4
    if meters < 22000:
        return 5
    if meters < EXTENDED_START_M:
        return 6
    # Extended tier: 7 yuan for [32 km, 52 km), 8 yuan for [52 km, 72 km), and so on.
    steps = (meters - EXTENDED_START_M) // EXTENDED_STEP_M
    return EXTENDED_BASE_FARE + steps


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Uses approximately 1.5 minutes per kilometer plus 5 minutes per transfer.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of transfers.

    Returns:
        float: Estimated travel time in minutes.

    Raises:
        ValueError: If inputs are negative or invalid.
    """
    try:
        meters = float(distance)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid distance: {distance!r}") from exc
    if meters < 0:
        raise ValueError("Distance must not be negative")
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("Transfer count must be a non-negative integer")
    return (meters / 1000.0) * 1.5 + transfer_count * 5.0
