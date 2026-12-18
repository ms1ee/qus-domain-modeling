"""
Fare and travel-time calculation for the Beijing Subway.

Fare structure:
    Distance is first rounded up to whole kilometers (ceiling rounding).
    0-6 km   : 3 yuan
    6-12 km  : 4 yuan
    12-22 km : 5 yuan
    22-32 km : 6 yuan
    > 32 km  : 6 yuan plus 1 yuan for every completed 20 km beyond 32 km
"""

import math

METERS_PER_KM = 1000

# (inclusive upper bound in km, fare in yuan), in ascending order.
FARE_TIERS = (
    (6, 3),
    (12, 4),
    (22, 5),
    (32, 6),
)

EXTENSION_START_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_STEP_FARE = 1

# Average operating speed of the subway (km/h) and time charged per transfer (min).
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MIN = 5.0


class InvalidValueError(TypeError, ValueError):
    """
    Raised for invalid numeric input.

    It is both a TypeError (wrong type) and a ValueError (invalid value), so
    callers catching either exception type handle it correctly.
    """


def _check_distance(distance):
    """
    Validate a distance in meters.

    Raises:
        InvalidValueError: If distance is not a real number, is NaN, or is negative.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise InvalidValueError("Distance must be a number of meters")
    if distance != distance:  # NaN check
        raise InvalidValueError("Distance must not be NaN")
    if distance < 0:
        raise InvalidValueError("Distance must be non-negative")


def _ceil_km(distance):
    """
    Convert meters to whole kilometers, rounding any fraction up.

    Integer meters use exact integer arithmetic; floats use math.ceil.
    """
    if isinstance(distance, int):
        return -((-distance) // METERS_PER_KM)
    return math.ceil(distance / METERS_PER_KM)


def Sum_money(distance):
    """
    Calculate the subway fare for a travel distance.

    Args:
        distance: Travel distance in meters. Fractional kilometers are rounded up.

    Returns:
        int: Fare in yuan.

    Raises:
        InvalidValueError: If distance is not a non-negative number
            (subclass of both TypeError and ValueError).
    """
    _check_distance(distance)
    km = _ceil_km(distance)
    for upper_km, fare in FARE_TIERS:
        if km <= upper_km:
            return fare
    # Each completed 20 km block beyond 32 km adds 1 yuan.
    extra_km = km - EXTENSION_START_KM
    extra_steps = extra_km // EXTENSION_STEP_KM
    return FARE_TIERS[-1][1] + extra_steps * EXTENSION_STEP_FARE


def calculate_estimated_time(distance, transfer_count):
    """
    Estimate the travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        float: Estimated travel time in minutes.

    Raises:
        InvalidValueError: If distance or transfer_count is invalid
            (subclass of both TypeError and ValueError).
    """
    _check_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise InvalidValueError("Transfer count must be an integer")
    if transfer_count < 0:
        raise InvalidValueError("Transfer count must be non-negative")
    travel_minutes = (distance / METERS_PER_KM) / AVERAGE_SPEED_KMH * 60.0
    return travel_minutes + transfer_count * TRANSFER_TIME_MIN
