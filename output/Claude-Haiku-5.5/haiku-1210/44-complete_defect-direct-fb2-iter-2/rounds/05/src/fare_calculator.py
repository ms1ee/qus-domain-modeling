"""Fare and travel-time calculation for the Beijing Subway.

Fare structure (distances in meters):
    0 m           : 0 yuan   (no travel, no fare)
    0 - 6 km      : 3 yuan   (6000 m inclusive)
    6 - 12 km     : 4 yuan   (12000 m inclusive)
    12 - 22 km    : 5 yuan   (22000 m inclusive)
    22 - 32 km    : 6 yuan   (32000 m inclusive)
    over 32 km    : 6 yuan + 1 yuan for every (started) 20 km beyond 32 km,
                    i.e. fractional 20 km blocks are rounded up (ceiling).
"""

import math

# (inclusive upper bound in meters, fare in yuan), checked in ascending order.
FARE_TIERS = [
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
]
EXTENSION_START_M = 32000
EXTENSION_STEP_M = 20000
EXTENSION_FARE_PER_STEP = 1

# Estimated-time model parameters.
AVERAGE_SPEED_KMH = 35.0        # average operating speed including stops
TRANSFER_TIME_MIN = 5.0         # average time spent per transfer, in minutes


class DistanceError(TypeError, ValueError):
    """Raised for invalid distance values or types.

    Inherits from both TypeError (wrong type) and ValueError (bad value), so
    callers catching either exception type handle it correctly.
    """


def _validate_distance(distance):
    """Ensure a distance is a non-negative, finite real number (in meters)."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise DistanceError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise DistanceError("distance must be finite")
    if distance < 0:
        raise DistanceError("distance must be non-negative")


def Sum_money(distance):
    """Compute the subway fare for a travel distance.

    Args:
        distance: Travelled distance in meters.

    Returns:
        int: Fare in yuan (0 for a zero-length trip).

    Raises:
        DistanceError: If the distance is invalid (subclass of TypeError and ValueError).
    """
    _validate_distance(distance)
    if distance == 0:
        return 0
    for upper_bound, fare in FARE_TIERS:
        if distance <= upper_bound:
            return fare
    extra = distance - EXTENSION_START_M
    return FARE_TIERS[-1][1] + math.ceil(extra / EXTENSION_STEP_M) * EXTENSION_FARE_PER_STEP


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time for a route.

    Args:
        distance: Total distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        float: Estimated travel time in minutes, rounded to one decimal place.

    Raises:
        DistanceError: If the distance is invalid.
        ValueError: If transfer_count is invalid.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    travel_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = travel_minutes + transfer_count * TRANSFER_TIME_MIN
    return round(total, 1)
