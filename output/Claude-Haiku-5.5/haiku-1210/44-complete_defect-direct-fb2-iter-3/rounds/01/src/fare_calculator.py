"""Fare and travel-time calculation for Beijing Subway trips.

Fare structure:
    0-6 km      : 3 yuan
    6-12 km     : 4 yuan
    12-22 km    : 5 yuan
    22-32 km    : 6 yuan
    beyond 32 km: 6 yuan + 1 yuan for every full 20 km beyond 32 km

Distances are rounded up to the next whole kilometre before the tier is
selected, so 6.1 km is charged as 7 km (4 yuan) and exactly 6.0 km as 6 km
(3 yuan).
"""

import math

# (upper bound in km inclusive, fare in yuan), in ascending order.
FARE_TIERS = [(6, 3), (12, 4), (22, 5), (32, 6)]
EXTENSION_BASE_KM = 32
EXTENSION_STEP_KM = 20

AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MIN = 4.0


def _validate_distance(distance):
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if distance < 0:
        raise ValueError("distance must not be negative")


def Sum_money(distance):
    """Return the fare in yuan for a trip of ``distance`` meters.

    Args:
        distance: Travelled distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If distance is not numeric.
        ValueError: If distance is negative.
    """
    _validate_distance(distance)
    km = math.ceil(distance / 1000.0)
    for upper_km, fare in FARE_TIERS:
        if km <= upper_km:
            return fare
    # Beyond 32 km: one extra yuan for each complete 20 km block past 32 km.
    extra_steps = (km - EXTENSION_BASE_KM) // EXTENSION_STEP_KM
    return FARE_TIERS[-1][1] + extra_steps


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    The estimate is the in-vehicle time at an average speed of 35 km/h plus a
    fixed allowance of 4 minutes for every transfer.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers on the trip.

    Returns:
        float: Estimated travel time in minutes, rounded to two decimals.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    in_vehicle = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    transfer_time = transfer_count * TRANSFER_TIME_MIN
    return round(in_vehicle + transfer_time, 2)
