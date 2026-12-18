"""
Fare calculation for the Beijing Subway.

Fare structure (distance in kilometers, rounded up):
    0-6 km    : 3 yuan
    6-12 km   : 4 yuan
    12-22 km  : 5 yuan
    22-32 km  : 6 yuan
    > 32 km   : 6 yuan plus 1 yuan for every further 20 km (or part thereof)
"""

import math

# (upper bound in km inclusive, fare in yuan)
BASE_FARE_TABLE = ((6, 3), (12, 4), (22, 5), (32, 6))
EXTENSION_THRESHOLD_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_STEP_YUAN = 1

# Average operating speed used for travel time estimation.
AVERAGE_SPEED_KMH = 35.0
# Average extra time per transfer (walking and waiting), in minutes.
TRANSFER_TIME_MINUTES = 5.0


def _check_number(value, name):
    """Validate a non-negative finite number and return it as float."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be a number")
    if math.isnan(value) or math.isinf(value):
        raise ValueError(f"{name} must be a finite number")
    if value < 0:
        raise ValueError(f"{name} must not be negative")
    return float(value)


def Sum_money(distance):
    """
    Calculate the subway fare for a travelled distance.

    Args:
        distance: Travelled distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative or not finite.
    """
    meters = _check_number(distance, "distance")
    # Ceiling rounding of fractional kilometers: any part of a km is charged as a full km.
    km = math.ceil(meters / 1000.0)
    for upper_km, fare in BASE_FARE_TABLE:
        if km <= upper_km:
            return fare
    extra_km = km - EXTENSION_THRESHOLD_KM
    steps = math.ceil(extra_km / EXTENSION_STEP_KM)
    return BASE_FARE_TABLE[-1][1] + steps * EXTENSION_STEP_YUAN


def calculate_estimated_time(distance, transfer_count):
    """
    Estimate the travel time of a journey.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers on the journey.

    Returns:
        float: Estimated travel time in minutes, rounded to two decimals.

    Raises:
        TypeError: If arguments have invalid types.
        ValueError: If arguments are negative or not finite.
    """
    meters = _check_number(distance, "distance")
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    travel_minutes = (meters / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = travel_minutes + transfer_count * TRANSFER_TIME_MINUTES
    return round(total, 2)
