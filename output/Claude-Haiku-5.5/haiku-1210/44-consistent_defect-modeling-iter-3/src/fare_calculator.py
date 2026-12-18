"""
Fare calculation and travel time estimation for Beijing Subway.

Fare structure (distances are rounded up to whole meters first):
    0 - 6 km        : 3 yuan
    6 - 12 km       : 4 yuan   (12 km itself -> 4 yuan)
    12 - 22 km      : 5 yuan   (21.999 km -> 5 yuan)
    22 - 32 km      : 6 yuan   (22 km -> 6 yuan, 32 km -> 6 yuan)
    over 32 km      : 7 yuan for 32-52 km, then +1 yuan per 20 km
                      (52-72 km: 8 yuan, 72-92 km: 9 yuan, ...)
"""

import math

# (inclusive upper bound in meters, fare in yuan) for distances up to 32 km.
_BASE_TIERS = (
    (6000, 3),
    (12000, 4),
    (21999, 5),
    (32000, 6),
)
_EXTENDED_START_METERS = 32000
_EXTENDED_STEP_METERS = 20000
_EXTENDED_BASE_FARE = 7

# Travel time model.
MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def Sum_money(distance):
    """Calculate the subway fare for a travelled distance.

    Args:
        distance: Travelled distance in meters. Fractional values are rounded up.

    Returns:
        int: Fare in yuan.

    Raises:
        ValueError: If the distance is not a finite non-negative number.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance) or distance < 0:
        raise ValueError("distance must be a finite non-negative number")

    meters = math.ceil(distance)
    for upper_bound, fare in _BASE_TIERS:
        if meters <= upper_bound:
            return fare

    # Extended tier: every started 20 km beyond 32 km adds one yuan.
    steps = math.ceil((meters - _EXTENDED_START_METERS) / _EXTENDED_STEP_METERS)
    return _EXTENDED_BASE_FARE + steps - 1


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers.

    Returns:
        float: Estimated time in minutes (about 1.5 min per km plus 5 min per transfer).

    Raises:
        ValueError: If inputs are negative.
    """
    if distance < 0 or transfer_count < 0:
        raise ValueError("distance and transfer_count must be non-negative")
    kilometers = distance / 1000.0
    return kilometers * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
