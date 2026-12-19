"""Beijing Subway fare calculation and travel time estimation.

Fare structure:
    0 - 6 km (exclusive of 6 km)   : 3 yuan
    6 km - 12 km                    : 4 yuan
    12 km - 22 km                   : 5 yuan
    22 km - 32 km                   : 6 yuan
    32 km and beyond               : 7 yuan, +1 yuan for every further 20 km

Boundary values follow the specification: exactly 6 km costs 4 yuan,
exactly 12 km costs 5 yuan, exactly 22 km costs 6 yuan and exactly
32 km costs 7 yuan. Fractional distances are rounded up to the next meter.
"""

import math

# (lower bound in meters inclusive, upper bound in meters exclusive, fare in yuan)
BASE_FARE_TIERS = (
    (0, 6000, 3),
    (6000, 12000, 4),
    (12000, 22000, 5),
    (22000, 32000, 6),
)
EXTENDED_TIER_START_M = 32000
EXTENDED_BASE_FARE = 7
EXTENDED_STEP_M = 20000
EXTENDED_STEP_FARE = 1

# Parameters used for the travel time estimate.
AVERAGE_SPEED_KMH = 35.0
BOARDING_MINUTES = 3.0
MINUTES_PER_TRANSFER = 5.0


def _validate_distance(distance):
    """Ensure the distance is a finite, non-negative number of meters."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must not be negative")


def Sum_money(distance):
    """Calculate the subway fare for a travel distance.

    Args:
        distance: Travel distance in meters (int or float). Fractions are rounded up.

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative, NaN or infinite.
    """
    _validate_distance(distance)
    meters = math.ceil(distance)
    for _, upper, fare in BASE_FARE_TIERS:
        if meters < upper:
            return fare
    extra_blocks = (meters - EXTENDED_TIER_START_M) // EXTENDED_STEP_M
    return EXTENDED_BASE_FARE + extra_blocks * EXTENDED_STEP_FARE


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    The estimate combines a fixed boarding allowance, the in-train time at an
    average speed of 35 km/h, and a fixed penalty for every transfer.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        float: Estimated travel time in minutes, rounded to two decimals.

    Raises:
        TypeError: If the arguments have the wrong type.
        ValueError: If the arguments are out of range.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    ride_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = BOARDING_MINUTES + ride_minutes + transfer_count * MINUTES_PER_TRANSFER
    return round(total, 2)
