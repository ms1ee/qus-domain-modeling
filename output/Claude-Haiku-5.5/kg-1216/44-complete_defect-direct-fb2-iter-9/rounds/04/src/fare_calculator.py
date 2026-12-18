"""Fare and travel-time calculation based on the Beijing Subway fare structure.

Fare structure (distance in meters; each tier is [lower, upper) so that a
distance exactly on a boundary belongs to the next tier):
    0 - 6 km    : 3 yuan    (distance < 6000 m)
    6 - 12 km   : 4 yuan    (6000 m <= distance < 12000 m)
    12 - 22 km  : 5 yuan    (12000 m <= distance < 22000 m)
    22 - 32 km  : 6 yuan    (22000 m <= distance < 32000 m)
    >= 32 km    : 7 yuan at 32 km, plus 1 yuan for every further full 20 km
"""

import math

# (exclusive upper bound in meters, fare in yuan)
FARE_TIERS_M = ((6000, 3), (12000, 4), (22000, 5), (32000, 6))
EXTENSION_START_M = 32000
EXTENSION_STEP_M = 20000
EXTENSION_BASE_FARE = 7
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
    _validate_distance(distance)
    for upper_m, fare in FARE_TIERS_M:
        if distance < upper_m:
            return fare
    steps = int((distance - EXTENSION_START_M) // EXTENSION_STEP_M)
    return EXTENSION_BASE_FARE + steps * EXTENSION_FARE_STEP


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
