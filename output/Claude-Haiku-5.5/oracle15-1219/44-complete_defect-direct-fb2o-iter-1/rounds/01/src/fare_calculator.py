"""
Fare calculation based on the Beijing Subway fare structure.

Fare tiers (distance in kilometers, rounded up to a whole kilometer):
    0-6 km   : 3 yuan
    6-12 km  : 4 yuan
    12-22 km : 5 yuan
    22-32 km : 6 yuan
    > 32 km  : 6 yuan + 1 yuan for every completed 20 km beyond 32 km
"""

import math


# (inclusive upper bound in km, fare in yuan)
FARE_TABLE = (
    (6, 3),
    (12, 4),
    (22, 5),
    (32, 6),
)
BASE_LIMIT_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_FARE_STEP = 1

AVERAGE_SPEED_KMH = 35.0
BOARDING_TIME_MIN = 2.0
TRANSFER_TIME_MIN = 5.0


def Sum_money(distance):
    """Return the fare in yuan for a trip of ``distance`` meters.

    The distance is converted to kilometers and rounded up (ceiling) so that
    any fraction of a kilometer is charged as a full kilometer. For trips
    beyond 32 km, one extra yuan is added for every completed 20 km step
    past 32 km. A zero-length trip is charged the minimum fare.

    Args:
        distance: travelled distance in meters (non-negative number).

    Returns:
        int: fare in yuan.

    Raises:
        TypeError: if ``distance`` is not a number.
        ValueError: if ``distance`` is negative.
    """
    if not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if distance < 0:
        raise ValueError("distance must be non-negative")

    km = math.ceil(distance / 1000.0)
    if km < 1:
        km = 1

    for upper_km, fare in FARE_TABLE:
        if km <= upper_km:
            return fare

    extra_steps = (km - BASE_LIMIT_KM) // EXTENSION_STEP_KM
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
