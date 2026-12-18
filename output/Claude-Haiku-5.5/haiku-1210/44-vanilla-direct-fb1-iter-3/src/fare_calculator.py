"""Fare calculation based on the Beijing Subway fare structure.

Fare tiers (left-closed, right-open intervals, distances in meters):
    [0, 6000)          -> 3 yuan
    [6000, 12000)      -> 4 yuan
    [12000, 22000)     -> 5 yuan
    [22000, 32000)     -> 6 yuan
    [32000, 52000)     -> 7 yuan
    [52000, 72000)     -> 8 yuan   (+1 yuan for every further 20 km)
Fractional distances are rounded up (ceiling) before the tier lookup.
"""

import math

# (lower bound in meters, fare in yuan) for the basic and progressive tiers.
FARE_TIERS = (
    (0, 3),
    (6000, 4),
    (12000, 5),
    (22000, 6),
)
EXTENDED_TIER_START = 32000   # meters
EXTENDED_TIER_BASE_FARE = 7   # yuan
EXTENDED_TIER_STEP = 20000    # meters per additional yuan

# Estimated-time model constants.
MINUTES_PER_KILOMETER = 1.5
MINUTES_PER_TRANSFER = 5.0


def Sum_money(distance):
    """Return the fare in yuan for a travelled distance given in meters.

    Args:
        distance: travelled distance in meters (int or float, non-negative).

    Returns:
        int: fare in yuan.

    Raises:
        TypeError: if distance is not a number.
        ValueError: if distance is negative, NaN or infinite.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must be non-negative")

    # Ceiling rounding for fractional distances.
    meters = math.ceil(distance)

    if meters >= EXTENDED_TIER_START:
        return EXTENDED_TIER_BASE_FARE + (meters - EXTENDED_TIER_START) // EXTENDED_TIER_STEP

    fare = FARE_TIERS[0][1]
    for lower_bound, tier_fare in FARE_TIERS:
        if meters >= lower_bound:
            fare = tier_fare
    return fare


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: travelled distance in meters.
        transfer_count: number of transfers.

    Returns:
        float: estimated time in minutes (about 1.5 min per km plus 5 min per transfer).
    """
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer count must be non-negative")
    kilometers = distance / 1000.0
    return kilometers * MINUTES_PER_KILOMETER + transfer_count * MINUTES_PER_TRANSFER
