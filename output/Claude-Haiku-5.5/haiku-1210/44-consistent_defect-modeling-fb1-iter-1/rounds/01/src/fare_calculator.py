"""
Beijing Subway fare calculation.

Fare structure (distances are rounded up to whole kilometers first):

* 0 - 6 km (inclusive):     3 yuan
* 6 - 12 km (inclusive):    4 yuan   (6 km exactly is 3 yuan, 12 km exactly is 4 yuan)
* 12 - 22 km (exclusive):   5 yuan   (22 km exactly enters the next tier)
* 22 - 32 km (inclusive):   6 yuan   (22 km -> 6 yuan, 32 km -> 6 yuan)
* Over 32 km:               6 yuan plus 1 yuan for every additional 20 km
  (32-52 km: 7 yuan, 52-72 km: 8 yuan, ...)
"""

import math

EXTENDED_START_KM = 32
EXTENDED_BASE_FARE = 6
EXTENDED_STEP_KM = 20

MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def _tier_fare_for_km(km):
    """Return the tiered fare for a whole-kilometer distance (km <= 32)."""
    if km <= 6:
        return 3
    if km <= 12:
        return 4
    if km < 22:
        return 5
    return 6


def Sum_money(distance):
    """Calculate the subway fare for a travel distance.

    Args:
        distance: Travel distance in meters (fractional values are rounded
            up to the next whole kilometer).

    Returns:
        int: Fare in yuan.

    Raises:
        ValueError: If the distance is missing, negative or not a number.
    """
    if distance is None:
        raise ValueError("distance must not be None")
    try:
        value = float(distance)
    except (TypeError, ValueError) as exc:
        raise ValueError("distance must be a number of meters") from exc
    if math.isnan(value) or value < 0:
        raise ValueError("distance must be a non-negative number of meters")

    # Ceiling rounding to whole kilometers; round(.., 6) removes float noise.
    km = math.ceil(round(value, 6) / 1000.0)

    if km <= EXTENDED_START_KM:
        return _tier_fare_for_km(km)

    extra_steps = math.ceil((km - EXTENDED_START_KM) / EXTENDED_STEP_KM)
    return EXTENDED_BASE_FARE + extra_steps


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of transfers.

    Returns:
        float: Estimated time in minutes (about 1.5 min/km plus 5 min per transfer).

    Raises:
        ValueError: If distance or transfer_count is negative.
    """
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    return (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
