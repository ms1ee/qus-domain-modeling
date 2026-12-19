"""Fare calculation and travel time estimation for Beijing Subway.

Fare structure (distance in kilometers, fractional kilometers are rounded up
to the next whole kilometer before the tier is determined):
    [0, 6) km:     3 yuan
    [6, 12) km:    4 yuan
    [12, 22) km:   5 yuan
    [22, 32) km:   6 yuan
    32 km and over: 7 yuan + 1 yuan for every completed 20 km beyond 32 km
"""

import math

# (exclusive upper bound in km, fare in yuan), ordered by bound.
FARE_TABLE = ((6, 3), (12, 4), (22, 5), (32, 6))
EXTENSION_START_KM = 32
EXTENSION_BASE_FARE = 7
EXTENSION_STEP_KM = 20
EXTENSION_STEP_FARE = 1

AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MIN = 4.0


def _validate_distance(distance):
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if not math.isfinite(distance):
        raise ValueError("distance must be finite")
    if distance < 0:
        raise ValueError("distance must be non-negative")


def Sum_money(distance):
    """Calculate the subway fare for a travelled distance.

    Args:
        distance: Travelled distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If distance is not numeric.
        ValueError: If distance is negative or not finite.
    """
    _validate_distance(distance)
    # Ceiling rounding: any fraction of a kilometer counts as a full kilometer.
    km = math.ceil(distance / 1000)
    for upper_km, fare in FARE_TABLE:
        if km < upper_km:
            return fare
    # 32 km and over: base extension fare plus 1 yuan per completed 20 km.
    completed_blocks = (km - EXTENSION_START_KM) // EXTENSION_STEP_KM
    return EXTENSION_BASE_FARE + completed_blocks * EXTENSION_STEP_FARE


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line changes.

    Returns:
        float: Estimated travel time in minutes, rounded to two decimals.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    travel_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    transfer_minutes = transfer_count * TRANSFER_TIME_MIN
    return float(round(travel_minutes + transfer_minutes, 2))
