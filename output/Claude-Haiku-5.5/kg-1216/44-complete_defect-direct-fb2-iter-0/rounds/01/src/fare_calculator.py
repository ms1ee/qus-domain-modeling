"""Fare calculation based on the Beijing Subway fare structure.

Fare structure (distance rounded UP to whole kilometers, tiers are half-open
intervals [lower, upper) so that a boundary distance belongs to the next tier):
  0  <= km < 6    : 3 yuan
  6  <= km < 12   : 4 yuan
  12 <= km < 22   : 5 yuan
  22 <= km < 32   : 6 yuan
  km >= 32        : 7 yuan for the first 20 km block starting at 32 km,
                    plus 1 yuan for every further started 20 km block
"""

import math

METERS_PER_KM = 1000

# (exclusive upper bound in km, fare in yuan) for the tiered section.
FARE_TIERS = [(6, 3), (12, 4), (22, 5), (32, 6)]
EXTENSION_BASE_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_BASE_FARE = 6

# Travel-time model parameters.
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MIN = 5.0


def _ceil_km(distance):
    """Round a distance in meters up to whole kilometers.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative.
    """
    if not isinstance(distance, (int, float)) or isinstance(distance, bool):
        raise TypeError("distance must be a number of meters")
    if distance < 0:
        raise ValueError("distance must be non-negative")
    return int(math.ceil(distance / METERS_PER_KM))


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
    km = _ceil_km(distance)
    for upper, fare in FARE_TIERS:
        if km < upper:
            return fare
    # km >= 32: base 7 yuan for the block starting at 32 km, then +1 per
    # additional started 20 km block.
    blocks = (km - EXTENSION_BASE_KM) // EXTENSION_STEP_KM
    return EXTENSION_BASE_FARE + 1 + int(blocks)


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
    if not isinstance(distance, (int, float)) or isinstance(distance, bool):
        raise TypeError("distance must be a number of meters")
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    travel_min = (distance / METERS_PER_KM) / AVERAGE_SPEED_KMH * 60.0
    transfer_min = transfer_count * TRANSFER_TIME_MIN
    return round(travel_min + transfer_min, 1)
