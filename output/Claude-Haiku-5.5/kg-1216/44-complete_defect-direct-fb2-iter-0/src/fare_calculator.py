"""Fare calculation based on the Beijing Subway fare structure.

Fare structure (distance in meters, tiers are half-open intervals [lower, upper)):
  0      <= d < 6000   : 3 yuan
  6000   <= d < 12000  : 4 yuan
  12000  <= d < 22000  : 5 yuan
  22000  <= d < 32000  : 6 yuan
  d >= 32000           : 7 yuan for the block starting at 32 km, plus 1 yuan
                         for every further full 20 km block
                         (32-52 km -> 7 yuan, 52-72 km -> 8 yuan, ...)

Fractional meters are rounded UP to whole meters before classification.
"""

import math

METERS_PER_KM = 1000

# Tier boundaries in meters and the fare for each tier [lower, upper).
FARE_TIERS = [
    (0, 3),
    (6000, 4),
    (12000, 5),
    (22000, 6),
]
EXTENSION_BASE_M = 32000
EXTENSION_STEP_M = 20000
EXTENSION_BASE_FARE = 7

# Travel-time model parameters.
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MIN = 5.0


def _validate_distance(distance):
    """Validate that distance is a non-negative number of meters.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative.
    """
    if not isinstance(distance, (int, float)) or isinstance(distance, bool):
        raise TypeError("distance must be a number of meters")
    if distance < 0:
        raise ValueError("distance must be non-negative")


def Sum_money(distance):
    """Compute the subway fare for a travel distance.

    Args:
        distance: Travel distance in meters.

    Returns:
        Fare in yuan (int).

    Raises:
        TypeError: If distance is not numeric.
        ValueError: If distance is negative.
    """
    _validate_distance(distance)
    meters = int(math.ceil(distance))
    fare = FARE_TIERS[0][1]
    for lower, tier_fare in FARE_TIERS:
        if meters >= lower:
            fare = tier_fare
    if meters < EXTENSION_BASE_M:
        return int(fare)
    extra = meters - EXTENSION_BASE_M
    return int(EXTENSION_BASE_FARE + extra // EXTENSION_STEP_M)


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of line transfers.

    Returns:
        Estimated time in minutes (float, one decimal place).

    Raises:
        TypeError: If distance is not numeric.
        ValueError: If distance or transfer_count is negative.
    """
    _validate_distance(distance)
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    travel_min = (distance / METERS_PER_KM) / AVERAGE_SPEED_KMH * 60.0
    transfer_min = transfer_count * TRANSFER_TIME_MIN
    return round(travel_min + transfer_min, 1)
