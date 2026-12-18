"""Fare and travel time calculation for the Beijing Subway.

Fare structure (distance in meters, fractional meters are rounded up):
    0 - 6 km      : 3 yuan
    6 - 12 km     : 4 yuan
    12 - 22 km    : 5 yuan
    22 - 32 km    : 6 yuan
    32 km and up : 7 yuan, plus 1 yuan for every further full 20 km
                    (32-52 km: 7 yuan, 52-72 km: 8 yuan, ...)
"""

import math

# (upper bound in meters exclusive, fare in yuan) for the basic/progressive tiers.
FARE_TIERS = (
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
)
EXTENDED_THRESHOLD_M = 32000
EXTENDED_BASE_FARE = 7
EXTENDED_STEP_M = 20000

AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MIN = 4.0
BOARDING_TIME_MIN = 2.0


def _check_distance(distance):
    """Validate a distance value and return it as a float.

    Raises:
        TypeError: If the value is not a real number.
        ValueError: If the value is NaN, infinite or negative.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError(f"Distance must be a number, got {distance!r}")
    value = float(distance)
    if math.isnan(value) or math.isinf(value):
        raise ValueError(f"Distance must be finite, got {distance!r}")
    if value < 0:
        raise ValueError(f"Distance must not be negative, got {distance!r}")
    return value


def Sum_money(distance):
    """Calculate the subway fare for a travel distance.

    Args:
        distance: Travel distance in meters (int or float). Fractional
            meters are rounded up before tier lookup.

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative, NaN or infinite.
    """
    meters = math.ceil(_check_distance(distance))
    for upper, fare in FARE_TIERS:
        if meters < upper:
            return fare
    # Extended tier: each full 20 km beyond 32 km adds 1 yuan. A tier is
    # entered at its lower bound, so 32000 m is 7 yuan and 52000 m is 8 yuan.
    extra_steps = (meters - EXTENDED_THRESHOLD_M) // EXTENDED_STEP_M
    return EXTENDED_BASE_FARE + extra_steps


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    The estimate combines in-vehicle time at an average speed, a fixed
    boarding allowance, and a waiting/walking allowance per transfer.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        float: Estimated travel time in minutes, rounded to one decimal place.

    Raises:
        TypeError / ValueError: For invalid distance or transfer count.
    """
    meters = _check_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    in_vehicle = (meters / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = in_vehicle + BOARDING_TIME_MIN + transfer_count * TRANSFER_TIME_MIN
    return round(total, 1)
