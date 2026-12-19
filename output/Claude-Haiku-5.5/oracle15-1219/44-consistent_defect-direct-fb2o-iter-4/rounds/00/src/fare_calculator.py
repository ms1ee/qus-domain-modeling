"""Fare and travel-time calculation for the Beijing Subway.

Fare structure (distances are rounded UP to whole kilometres, so every
boundary value enters the next tier):

    0  - 5  km  : 3 yuan   (boundary 6 km enters the next tier)
    6  - 11 km  : 4 yuan
    12 - 21 km  : 5 yuan
    22 - 32 km  : 6 yuan   (32 km itself is still 6 yuan)
    > 32 km     : 6 yuan + 1 yuan per additional 20 km
                  (32-52 km: 7 yuan, 52-72 km: 8 yuan, ...)
"""

import math

BASE_FARE = 3
TIER_LIMITS_KM = ((6, 3), (12, 4), (22, 5))  # (exclusive upper bound, fare)
MAX_STANDARD_KM = 32
MAX_STANDARD_FARE = 6
EXTENDED_STEP_KM = 20

AVERAGE_MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def Sum_money(distance):
    """Compute the subway fare for a travel distance.

    Args:
        distance: Travel distance in meters (int or float, non-negative).

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative, NaN, or infinite.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must not be negative")

    # Ceiling rounding to whole kilometres: any fraction enters the next km.
    km = math.ceil(distance / 1000)

    for upper_km, fare in TIER_LIMITS_KM:
        if km < upper_km:
            return fare
    if km <= MAX_STANDARD_KM:
        return MAX_STANDARD_FARE
    extra_steps = math.ceil((km - MAX_STANDARD_KM) / EXTENDED_STEP_KM)
    return MAX_STANDARD_FARE + extra_steps


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of line transfers.

    Returns:
        float: Estimated travel time in minutes (about 1.5 min per km plus
        about 5 min per transfer).
    """
    if distance < 0:
        raise ValueError("distance must not be negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    return (distance / 1000.0) * AVERAGE_MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
