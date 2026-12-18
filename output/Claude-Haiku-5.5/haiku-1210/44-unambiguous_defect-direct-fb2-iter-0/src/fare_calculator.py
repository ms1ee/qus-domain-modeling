"""
Fare and travel time calculation for the Beijing Subway.

Fare structure:
    0 - <6 km        : 3 yuan
    6 - <12 km       : 4 yuan
    12 - <22 km      : 5 yuan
    22 - <32 km      : 6 yuan
    >= 32 km         : 7 yuan, plus 1 yuan for every further 20 km
Boundary values follow the PRD: 6000 m -> 4 yuan, 12000 m -> 5 yuan,
22000 m -> 6 yuan, 32000 m -> 7 yuan. Fractional meters are rounded up.
"""

import math

AVERAGE_SPEED_KMH = 35.0      # average operating speed of the metro
BOARDING_OVERHEAD_MIN = 2.0   # fixed time for entering and leaving stations
TRANSFER_TIME_MIN = 4.0       # walking time for each line change


def _validate_distance(distance):
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance cannot be negative")


def Sum_money(distance):
    """Return the subway fare in yuan for a travel distance.

    Args:
        distance: Travelled distance in meters (fractions are rounded up).

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative, NaN or infinite.
    """
    _validate_distance(distance)
    meters = math.ceil(distance)
    if meters < 6000:
        return 3
    if meters < 12000:
        return 4
    if meters < 22000:
        return 5
    if meters < 32000:
        return 6
    return 7 + (meters - 32000) // 20000


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line changes along the route.

    Returns:
        float: Estimated travel time in minutes.

    Raises:
        TypeError: If the arguments are not numbers.
        ValueError: If the arguments are negative or invalid.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count cannot be negative")
    travel_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return BOARDING_OVERHEAD_MIN + travel_minutes + transfer_count * TRANSFER_TIME_MIN
