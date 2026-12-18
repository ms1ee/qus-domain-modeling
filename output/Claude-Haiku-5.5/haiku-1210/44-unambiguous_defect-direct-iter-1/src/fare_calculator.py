"""Fare and travel-time calculation for the Beijing Subway.

Fare structure:
    0 - 6 km (exclusive of 6000 m)    : 3 yuan
    6 - 12 km                         : 4 yuan
    12 - 22 km                        : 5 yuan
    22 - 32 km                        : 6 yuan
    32 km and above                   : 7 yuan, +1 yuan for every further 20 km
Boundary values follow the PRD: 6000 m -> 4, 12000 m -> 5, 22000 m -> 6, 32000 m -> 7.
Fractional meters are rounded up before the tier lookup.
"""

import math

TIER_BOUNDARIES_M = (6000, 12000, 22000, 32000)
TIER_FARES = (3, 4, 5, 6)
EXTENDED_BASE_FARE = 7
EXTENDED_STEP_M = 20000

AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MIN = 5.0


def _validate_distance(distance):
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError(f"Distance must be a number of meters, got {distance!r}")
    if not math.isfinite(distance):
        raise ValueError("Distance must be a finite number")
    if distance < 0:
        raise ValueError("Distance must be non-negative")


def Sum_money(distance):
    """Return the subway fare in yuan for a trip of ``distance`` meters.

    Args:
        distance: Travelled distance in meters (fractions are rounded up).

    Returns:
        int: Fare in yuan.

    Raises:
        ValueError: If the distance is not a valid non-negative number.
    """
    _validate_distance(distance)
    meters = math.ceil(distance)
    for boundary, fare in zip(TIER_BOUNDARIES_M, TIER_FARES):
        if meters < boundary:
            return fare
    # Extended tier: 7 yuan at 32 km, then +1 yuan per started 20 km block beyond 32 km.
    extra = meters - TIER_BOUNDARIES_M[-1]
    steps = -(-extra // EXTENDED_STEP_M)  # ceiling division
    return EXTENDED_BASE_FARE + max(0, steps - 1)


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    The estimate uses an average operating speed of 35 km/h plus a fixed
    penalty of 5 minutes per transfer (walking and waiting).

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line changes.

    Returns:
        float: Estimated travel time in minutes, rounded to one decimal place.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    riding_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return round(riding_minutes + transfer_count * TRANSFER_TIME_MIN, 1)
