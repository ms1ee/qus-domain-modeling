"""
Fare and travel-time calculation for the Beijing Subway.

Fare structure (distance is rounded up to whole kilometers):
    0-6 km   : 3 yuan
    6-12 km  : 4 yuan
    12-22 km : 5 yuan
    22-32 km : 6 yuan
    > 32 km  : 6 yuan plus 1 yuan for every further 20 km (or part thereof)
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


def _check_distance(distance):
    """Validate a distance in meters."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("Distance must be a number of meters")
    if distance != distance:  # NaN check
        raise ValueError("Distance must not be NaN")
    if distance < 0:
        raise ValueError("Distance must be non-negative")


def Sum_money(distance):
    """
    Calculate the subway fare for a travel distance.

    Args:
        distance: Travel distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative or NaN.
    """
    _check_distance(distance)
    # Round fractional kilometers up (boundary handling).
    km = math.ceil(distance / METERS_PER_KM)
    for upper_km, fare in FARE_TIERS:
        if km <= upper_km:
            return fare
    extra_km = km - EXTENSION_START_KM
    extra_steps = math.ceil(extra_km / EXTENSION_STEP_KM)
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
        TypeError: If distance is not a number or transfer_count is not an integer.
        ValueError: If distance or transfer_count is negative.
    """
    _check_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("Transfer count must be an integer")
    if transfer_count < 0:
        raise ValueError("Transfer count must be non-negative")
    travel_minutes = (distance / METERS_PER_KM) / AVERAGE_SPEED_KMH * 60.0
    return travel_minutes + transfer_count * TRANSFER_TIME_MIN
