"""Fare calculation for the Beijing Subway.

Fare structure:
    0 - 6 km (exclusive of 6 km)   : 3 yuan
    6 - 12 km                      : 4 yuan
    12 - 22 km                     : 5 yuan
    22 - 32 km                     : 6 yuan
    32 km and above                : 7 yuan, +1 yuan for every further 20 km

Fractional meters are rounded up to the next whole meter before the lookup.
"""

import math

BASIC_FARE_TIERS = (
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
)
EXTENDED_BASE_DISTANCE_M = 32000
EXTENDED_BASE_FARE = 7
EXTENDED_STEP_M = 20000

# Average operating speed including stops, in km/h.
AVERAGE_SPEED_KMH = 35.0
# Fixed boarding/acceleration time added to every trip (minutes).
BOARDING_TIME_MIN = 2.0
# Walking/waiting time added per transfer (minutes).
TRANSFER_TIME_MIN = 4.0


def _validate_distance(distance):
    """Validate and normalise a distance value to a non-negative whole-meter int."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if isinstance(distance, float):
        if math.isnan(distance):
            raise ValueError("distance must not be NaN")
        if math.isinf(distance):
            raise ValueError("distance must be finite")
    if distance < 0:
        raise ValueError("distance must be non-negative")
    return math.ceil(distance)


def Sum_money(distance) -> int:
    """Return the subway fare in yuan for a trip of ``distance`` meters.

    Boundary behaviour:
        6000 m  -> 4 yuan, 12000 m -> 5 yuan,
        22000 m -> 6 yuan, 32000 m -> 7 yuan.

    Args:
        distance: Travel distance in meters (int or float; fractions are rounded up).

    Returns:
        Fare in yuan as an int.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative, NaN or infinite.
    """
    meters = _validate_distance(distance)
    for upper_bound, fare in BASIC_FARE_TIERS:
        if meters < upper_bound:
            return fare
    return EXTENDED_BASE_FARE + (meters - EXTENDED_BASE_DISTANCE_M) // EXTENDED_STEP_M


def calculate_estimated_time(distance, transfer_count) -> float:
    """Estimate the travel time in minutes.

    The estimate combines riding time at an average speed, a fixed boarding
    allowance, and a waiting/walking allowance for every transfer.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of line transfers on the route.

    Returns:
        Estimated time in minutes, rounded to one decimal place.

    Raises:
        TypeError / ValueError: On invalid inputs.
    """
    meters = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    riding = (meters / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = riding + BOARDING_TIME_MIN + transfer_count * TRANSFER_TIME_MIN
    return round(total, 1)
