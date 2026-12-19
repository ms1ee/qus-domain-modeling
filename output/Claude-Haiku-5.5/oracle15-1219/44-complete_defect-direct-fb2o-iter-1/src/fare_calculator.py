"""
Fare calculation based on the Beijing Subway fare structure.

Distances are converted to whole kilometers by rounding up (ceiling), so any
fraction of a kilometer is charged as a full kilometer. A zero-length trip
costs nothing. The fare tiers are then applied:

    0          : 0 yuan   (no travel)
    1-6 km     : 3 yuan   (up to and including 6 km)
    6-12 km    : 4 yuan   (up to and including 12 km)
    12-22 km   : 5 yuan   (up to and including 22 km)
    22-32 km   : 6 yuan   (up to and including 32 km)
    > 32 km    : 6 yuan + 1 yuan for every 20 km (or part thereof) beyond 32 km
"""

import math


# (inclusive upper bound in whole km, fare in yuan)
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

    The distance is rounded up to whole kilometers and mapped to the fare
    tiers. A zero-length trip returns 0. Beyond 32 km, one extra yuan is added
    for every 20 km (or part thereof) beyond 32 km.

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

    if distance == 0:
        return 0

    km = math.ceil(distance / 1000.0)
    if km < 1:
        km = 1

    for upper_km, fare in FARE_TABLE:
        if km <= upper_km:
            return fare

    extra_steps = math.ceil((km - BASE_LIMIT_KM) / EXTENSION_STEP_KM)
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
