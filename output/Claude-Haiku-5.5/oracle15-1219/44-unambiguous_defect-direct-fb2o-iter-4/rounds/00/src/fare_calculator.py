"""Fare and travel time calculation for the Beijing Subway.

Fare structure (distances in meters):
    0      <= d < 6000        : 3 yuan
    6000   <= d < 12000      : 4 yuan
    12000  <= d < 22000      : 5 yuan
    22000  <= d < 32000      : 6 yuan
    d      >= 32000          : 7 yuan, plus 1 yuan for every further 20 km
Fractional meters are rounded up to the next whole meter before lookup.
"""

import math

FARE_TIERS = (
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
)
EXTENDED_BASE_DISTANCE_M = 32000
EXTENDED_BASE_FARE = 7
EXTENDED_STEP_M = 20000

AVERAGE_SPEED_KMH = 35.0     # average running speed including station stops
TRANSFER_TIME_MIN = 4.0      # walking and waiting time per transfer
BOARDING_TIME_MIN = 2.0      # initial boarding overhead


def Sum_money(distance):
    """Return the fare in yuan for a trip of ``distance`` meters.

    Args:
        distance: Travel distance in meters (int or float).

    Returns:
        Integer fare in yuan.

    Raises:
        TypeError: If distance is not a real number.
        ValueError: If distance is negative, NaN or infinite.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if not math.isfinite(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must be non-negative")

    meters = math.ceil(distance)  # round fractional meters up
    for upper_bound, fare in FARE_TIERS:
        if meters < upper_bound:
            return fare
    extra_steps = (meters - EXTENDED_BASE_DISTANCE_M) // EXTENDED_STEP_M
    return EXTENDED_BASE_FARE + int(extra_steps)


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        Estimated travel time in minutes, rounded to one decimal place.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if not math.isfinite(distance) or distance < 0:
        raise ValueError("distance must be a non-negative finite number")
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")

    riding = distance / 1000.0 / AVERAGE_SPEED_KMH * 60.0
    minutes = riding + transfer_count * TRANSFER_TIME_MIN + BOARDING_TIME_MIN
    return round(minutes, 1)
