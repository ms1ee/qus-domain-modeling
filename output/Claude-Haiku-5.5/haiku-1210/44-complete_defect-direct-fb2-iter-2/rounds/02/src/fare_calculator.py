"""Fare and travel-time calculation for the Beijing Subway.

Fare structure:
    0 - 6 km      : 3 yuan
    6 - 12 km     : 4 yuan
    12 - 22 km    : 5 yuan
    22 - 32 km    : 6 yuan
    over 32 km    : 6 yuan + 1 yuan for every full 20 km beyond 32 km

Fractional distances are rounded up to whole kilometres (ceiling) before the
fare is looked up, so 6.2 km is charged as 7 km.
"""

import math

# (inclusive upper bound in whole kilometres, fare in yuan), in ascending order.
FARE_TIERS = [
    (6, 3),
    (12, 4),
    (22, 5),
    (32, 6),
]
EXTENSION_START_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_FARE_PER_STEP = 1

# Estimated-time model parameters.
AVERAGE_SPEED_KMH = 35.0        # average operating speed including stops
TRANSFER_TIME_MIN = 5.0         # average time spent per transfer, in minutes


def _validate_distance(distance):
    """Ensure a distance is a non-negative, finite real number (in meters)."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be finite")
    if distance < 0:
        raise ValueError("distance must be non-negative")


def Sum_money(distance):
    """Compute the subway fare for a travel distance.

    Args:
        distance: Travelled distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        ValueError: If the distance is invalid.
    """
    _validate_distance(distance)
    km = math.ceil(distance / 1000.0)
    for upper_km, fare in FARE_TIERS:
        if km <= upper_km:
            return fare
    full_blocks = (km - EXTENSION_START_KM) // EXTENSION_STEP_KM
    return FARE_TIERS[-1][1] + full_blocks * EXTENSION_FARE_PER_STEP


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time for a route.

    Args:
        distance: Total distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        float: Estimated travel time in minutes, rounded to one decimal place.

    Raises:
        ValueError: If the inputs are invalid.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    travel_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = travel_minutes + transfer_count * TRANSFER_TIME_MIN
    return round(total, 1)
