"""Fare and travel-time calculation for the Beijing Subway.

Fare structure:
    0-6 km      : 3 yuan
    6-12 km     : 4 yuan
    12-22 km    : 5 yuan
    22-32 km    : 6 yuan
    over 32 km  : 6 yuan + 1 yuan for every further (started) 20 km

Distances are rounded up to whole kilometers before the tier lookup.
"""

import math


# (upper bound in km inclusive, fare in yuan), ordered by distance.
FARE_TABLE = (
    (6, 3),
    (12, 4),
    (22, 5),
    (32, 6),
)
EXTENSION_BASE_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_STEP_FARE = 1

# Parameters for the estimated travel time.
AVERAGE_SPEED_KMH = 35.0     # average running speed including station stops
TRANSFER_TIME_MIN = 5.0      # walking and waiting time per transfer
BOARDING_TIME_MIN = 2.0      # initial platform waiting time


def _validate_distance(distance):
    """Validate a distance value in meters and return it as a float."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError(f"distance must be a number of meters, got {type(distance).__name__}")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must not be negative")
    return float(distance)


def _ceil_km(distance_m):
    """Round a distance in meters up to whole kilometers."""
    return math.ceil(distance_m / 1000.0)


def Sum_money(distance):
    """Calculate the subway fare for a travelled distance.

    Args:
        distance: travelled distance in meters.

    Returns:
        int: fare in yuan.

    Raises:
        TypeError: if distance is not a number.
        ValueError: if distance is negative or not finite.
    """
    meters = _validate_distance(distance)
    km = _ceil_km(meters)
    if km <= 0:
        return FARE_TABLE[0][1]
    for upper_km, fare in FARE_TABLE:
        if km <= upper_km:
            return fare
    extra_km = km - EXTENSION_BASE_KM
    extra_steps = -(-extra_km // EXTENSION_STEP_KM)  # ceiling division
    return FARE_TABLE[-1][1] + extra_steps * EXTENSION_STEP_FARE


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: travelled distance in meters.
        transfer_count: number of line changes.

    Returns:
        float: estimated time in minutes, rounded to two decimals.

    Raises:
        TypeError / ValueError: for invalid inputs.
    """
    meters = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    travel_min = (meters / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = BOARDING_TIME_MIN + travel_min + transfer_count * TRANSFER_TIME_MIN
    return round(total, 2)
