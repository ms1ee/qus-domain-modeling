"""Fare and travel time calculation for the Beijing Subway.

Fare structure (distance in metres, boundaries are inclusive on the lower end):
    0 - 6 km      : 3 yuan
    6 - 12 km     : 4 yuan
    12 - 22 km    : 5 yuan
    22 - 32 km    : 6 yuan
    over 32 km    : 7 yuan, plus 1 yuan for every further 20 km
"""

import math

# (upper bound exclusive in metres, fare in yuan) for the basic/progressive tiers.
FARE_TIERS = (
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
)
EXTENDED_START_M = 32000
EXTENDED_BASE_FARE = 7
EXTENDED_STEP_M = 20000

AVERAGE_SPEED_KMH = 35.0
BOARDING_TIME_MIN = 3.0
TRANSFER_TIME_MIN = 5.0


def Sum_money(distance):
    """Return the subway fare in yuan for a trip of ``distance`` metres.

    Fractional metres are rounded up to the next whole metre before the
    tier lookup, so any distance that enters a new tier is charged the
    higher fare.

    Raises:
        TypeError: if distance is not a number.
        ValueError: if distance is negative or not finite.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError(f"distance must be a number of metres, got {distance!r}")
    if not math.isfinite(distance):
        raise ValueError("distance must be finite")
    if distance < 0:
        raise ValueError("distance must not be negative")

    metres = math.ceil(distance)
    for limit, fare in FARE_TIERS:
        if metres < limit:
            return fare

    # Extended tier: fare rises by 1 yuan for every 20 km beyond 32 km.
    extra_steps = (metres - EXTENDED_START_M) // EXTENDED_STEP_M
    return EXTENDED_BASE_FARE + int(extra_steps)


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    The estimate combines a fixed boarding allowance, the in-vehicle time at
    an average operating speed, and a fixed penalty per line change.

    Args:
        distance: travelled distance in metres.
        transfer_count: number of transfers on the route.

    Returns:
        float: estimated time in minutes, rounded to one decimal place.

    Raises:
        TypeError / ValueError: for invalid arguments.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of metres")
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if not math.isfinite(distance) or distance < 0:
        raise ValueError("distance must be a finite non-negative number")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")

    km = distance / 1000.0
    minutes = (
        BOARDING_TIME_MIN
        + km / AVERAGE_SPEED_KMH * 60.0
        + transfer_count * TRANSFER_TIME_MIN
    )
    return round(minutes, 1)
