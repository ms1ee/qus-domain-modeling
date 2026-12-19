"""
Fare calculation based on the Beijing Subway fare structure.

Fare tiers use half-open intervals on the raw distance in meters, so each
tier includes its lower bound and excludes its upper bound:

    [0, 6 km)     : 3 yuan
    [6 km, 12 km) : 4 yuan
    [12 km, 22 km): 5 yuan
    [22 km, 32 km): 6 yuan
    >= 32 km      : 6 yuan + 1 yuan for every full 20 km beyond 32 km
"""

import math


# (exclusive upper bound in meters, fare in yuan)
FARE_TABLE = (
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
)
BASE_LIMIT_M = 32000
EXTENSION_STEP_M = 20000
EXTENSION_FARE_STEP = 1

AVERAGE_SPEED_KMH = 35.0
BOARDING_TIME_MIN = 2.0
TRANSFER_TIME_MIN = 5.0


def Sum_money(distance):
    """Return the fare in yuan for a trip of ``distance`` meters.

    Tier boundaries are lower-inclusive: a distance equal to a boundary
    belongs to the higher tier. Beyond 32 km, one extra yuan is added for
    every full 20 km past 32 km.

    Args:
        distance: travelled distance in meters (non-negative number).

    Returns:
        int: fare in yuan.

    Raises:
        TypeError: if ``distance`` is not a number.
        ValueError: if ``distance`` is negative.
    """
    if not isinstance(distance, (int, float)) or isinstance(distance, bool):
        raise TypeError("distance must be a number of meters")
    if distance < 0:
        raise ValueError("distance must be non-negative")

    for upper_m, fare in FARE_TABLE:
        if distance < upper_m:
            return fare

    extra_steps = math.floor((distance - BASE_LIMIT_M) / EXTENSION_STEP_M)
    return FARE_TABLE[-1][1] + extra_steps * EXTENSION_FARE_STEP


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    The estimate combines a fixed boarding time, in-vehicle time at an average
    operating speed, and a fixed penalty for every transfer.

    Args:
        distance: travelled distance in meters.
        transfer_count: number of transfers on the route.

    Returns:
        float: estimated travel time in minutes.
    """
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    travel_min = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = BOARDING_TIME_MIN + travel_min + transfer_count * TRANSFER_TIME_MIN
    return round(total, 2)
