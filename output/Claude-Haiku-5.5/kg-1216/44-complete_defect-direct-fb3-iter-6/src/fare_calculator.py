"""
Fare calculation for the Beijing Subway.

Fare structure (distance in meters, rounded up to whole kilometers):
    0 - 6 km (inclusive)      : 3 yuan
    6 - 12 km (inclusive)     : 4 yuan
    12 - 22 km (inclusive)    : 5 yuan
    22 - 32 km (inclusive)    : 6 yuan
    over 32 km                : 6 yuan plus 1 yuan for every started 20 km
                                beyond 32 km

Any fractional part of a kilometer is charged as a full kilometer
(ceiling rounding), so 6.5 km is charged as 7 km.
"""

import math

# Tier table: (upper bound in whole km inclusive, fare in yuan), ascending.
BASE_FARE_TABLE = (
    (6, 3),
    (12, 4),
    (22, 5),
    (32, 6),
)
EXTENSION_THRESHOLD_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_STEP_YUAN = 1

# Average operating speed used for travel time estimation.
AVERAGE_SPEED_KMH = 35.0
# Average extra time per transfer (walking and waiting), in minutes.
TRANSFER_TIME_MINUTES = 5.0


class InvalidNumberError(TypeError, ValueError):
    """
    Raised when a numeric argument has the wrong type.

    It derives from both TypeError and ValueError so that callers validating
    input with either exception type handle it correctly.
    """


def _check_number(value, name):
    """
    Validate a non-negative finite number and return it as float.

    Raises:
        InvalidNumberError: If value is not a real number (bool excluded).
        ValueError: If value is NaN, infinite or negative.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InvalidNumberError(f"{name} must be a number, got {type(value).__name__}")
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
        InvalidNumberError: If distance is not a number (a TypeError and ValueError).
        ValueError: If distance is negative or not finite.
    """
    meters = _check_number(distance, "distance")
    km = math.ceil(meters / 1000.0)
    for upper_km, fare in BASE_FARE_TABLE:
        if km <= upper_km:
            return fare
    extra = km - EXTENSION_THRESHOLD_KM
    steps = math.ceil(extra / EXTENSION_STEP_KM)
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
        InvalidNumberError: If arguments have invalid types.
        ValueError: If arguments are negative or not finite.
    """
    meters = _check_number(distance, "distance")
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise InvalidNumberError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    travel_minutes = (meters / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = travel_minutes + transfer_count * TRANSFER_TIME_MINUTES
    return round(total, 2)
