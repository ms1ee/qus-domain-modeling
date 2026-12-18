"""
Fare calculation for the Beijing Subway.

Fare structure (distance in kilometers after ceiling rounding):
    0  - under 6 km        : 3 yuan
    6  - under 12 km       : 4 yuan
    12 - under 22 km       : 5 yuan
    22 - 32 km (inclusive) : 6 yuan
    over 32 km             : 6 yuan plus 1 yuan for every 20 km
                             (or part thereof) beyond 32 km

Fractional kilometers are rounded up (ceiling) before the tier lookup, so a
distance of 5.5 km is charged as 6 km.
"""

import math

# Tier table: (lower bound in whole km inclusive, fare in yuan), ascending.
BASE_FARE_TABLE = (
    (0, 3),
    (6, 4),
    (12, 5),
    (22, 6),
)
EXTENSION_THRESHOLD_KM = 32
EXTENSION_BASE_FARE = 6
EXTENSION_STEP_KM = 20
EXTENSION_STEP_YUAN = 1

# Average operating speed used for travel time estimation.
AVERAGE_SPEED_KMH = 35.0
# Average extra time per transfer (walking and waiting), in minutes.
TRANSFER_TIME_MINUTES = 5.0


def _check_number(value, name):
    """Validate a non-negative finite number and return it as float."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be a number")
    if math.isnan(value) or math.isinf(value):
        raise ValueError(f"{name} must be a finite number")
    if value < 0:
        raise ValueError(f"{name} must not be negative")
    return float(value)


def Sum_money(distance):
    """
    Calculate the subway fare for a travelled distance.

    Args:
        distance: Travelled distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative or not finite.
    """
    meters = _check_number(distance, "distance")
    # Ceiling rounding of fractional kilometers.
    km = math.ceil(meters / 1000.0)
    if km > EXTENSION_THRESHOLD_KM:
        extra = km - EXTENSION_THRESHOLD_KM
        steps = math.ceil(extra / EXTENSION_STEP_KM)
        return EXTENSION_BASE_FARE + steps * EXTENSION_STEP_YUAN
    fare = BASE_FARE_TABLE[0][1]
    for lower, tier_fare in BASE_FARE_TABLE:
        if km >= lower:
            fare = tier_fare
    return fare


def calculate_estimated_time(distance, transfer_count):
    """
    Estimate the travel time of a journey.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers on the journey.

    Returns:
        float: Estimated travel time in minutes, rounded to two decimals.

    Raises:
        TypeError: If arguments have invalid types.
        ValueError: If arguments are negative or not finite.
    """
    meters = _check_number(distance, "distance")
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    travel_minutes = (meters / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = travel_minutes + transfer_count * TRANSFER_TIME_MINUTES
    return round(total, 2)
