"""Fare and travel-time calculation based on the Beijing Subway fare structure.

Fare structure (distance rounded up to the next whole kilometer for tier lookup):
    0 - 6 km    : 3 yuan
    6 - 12 km   : 4 yuan
    12 - 22 km  : 5 yuan
    22 - 32 km  : 6 yuan
    > 32 km     : 6 yuan + 1 yuan for every further full 20 km beyond 32 km
"""

import math

# (upper bound in whole kilometers, inclusive; fare in yuan)
FARE_TIERS = ((6, 3), (12, 4), (22, 5), (32, 6))
EXTENSION_KM_STEP = 20
EXTENSION_FARE_STEP = 1

# Simple travel-time model used for the estimated time in reports.
AVERAGE_SPEED_KMH = 35.0
TRANSFER_WAIT_MIN = 4.0


class FareCalculationError(Exception):
    """Raised when a fare or travel-time calculation cannot be completed."""


def _validate_distance(distance):
    """Ensure ``distance`` is a finite, non-negative real number (meters)."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must not be negative")


def billable_kilometers(distance):
    """Convert meters to the billable whole kilometers (rounded up).

    Args:
        distance: Distance in meters.

    Returns:
        int: Ceiling of the distance in kilometers.
    """
    _validate_distance(distance)
    return math.ceil(distance / 1000)


def Sum_money(distance):
    """Calculate the subway fare for a travelled distance.

    Args:
        distance: Travelled distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError / ValueError: If the distance is invalid.
    """
    km = billable_kilometers(distance)
    for upper_km, fare in FARE_TIERS:
        if km <= upper_km:
            return fare
    base_km, base_fare = FARE_TIERS[-1]
    extra_km = km - base_km
    steps = extra_km // EXTENSION_KM_STEP
    return base_fare + steps * EXTENSION_FARE_STEP


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line transfers on the route.

    Returns:
        float: Estimated travel time in minutes, rounded to two decimals.

    Raises:
        TypeError / ValueError: If the inputs are invalid.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    riding_min = (distance / 1000) / AVERAGE_SPEED_KMH * 60.0
    total = riding_min + transfer_count * TRANSFER_WAIT_MIN
    return round(total, 2)
