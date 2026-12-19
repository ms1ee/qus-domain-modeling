"""Fare and travel-time calculation for the Beijing Subway.

Fare tiers use left-closed, right-open intervals: a distance equal to a
tier boundary is charged at the next higher tier. Fractional meters are
rounded up to a whole meter before the lookup.

    [0, 6000) m          : 3 yuan
    [6000, 12000) m      : 4 yuan
    [12000, 22000) m     : 5 yuan
    [22000, 32000) m     : 6 yuan
    [32000, ...) m       : 7 yuan, plus 1 yuan for every additional 20 km
                           (32000-51999 m: 7 yuan, 52000-71999 m: 8 yuan, ...)
"""

import math

BASE_FARE = 3
TIER_BOUNDARIES_M = ((6000, 4), (12000, 5), (22000, 6), (32000, 7))
EXTENDED_START_M = 32000
EXTENDED_STEP_M = 20000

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

    # Ceiling rounding of fractional meters to a whole meter.
    meters = math.ceil(distance)

    if meters < 6000:
        return BASE_FARE
    if meters < 12000:
        return 4
    if meters < 22000:
        return 5
    if meters < EXTENDED_START_M:
        return 6
    return 7 + (meters - EXTENDED_START_M) // EXTENDED_STEP_M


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
