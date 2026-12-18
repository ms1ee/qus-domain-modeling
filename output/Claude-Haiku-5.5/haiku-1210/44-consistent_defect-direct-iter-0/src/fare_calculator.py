"""Fare and travel-time calculation for Beijing Subway journeys.

Fare structure (distance rounded up to whole kilometers):
    up to 6 km          -> 3 yuan
    over 6 km, up to 12 -> 4 yuan
    over 12 km, below 22 -> 5 yuan
    22 km up to 32 km   -> 6 yuan
    over 32 km          -> 6 yuan + 1 yuan for every further 20 km
                           (32-52 km: 7 yuan, 52-72 km: 8 yuan, ...)

Boundary values follow the PRD examples: 6000 m -> 3 yuan,
12000 m -> 4 yuan, 22000 m -> 6 yuan, 32000 m -> 6 yuan.
"""

import math
import numbers


MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def _validate_distance(distance):
    """Validate a distance in meters.

    Raises:
        TypeError: if the value is not a real number.
        ValueError: if the value is NaN, infinite or negative.
    """
    if isinstance(distance, bool) or not isinstance(distance, numbers.Real):
        raise TypeError("distance must be a real number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must not be negative")


def Sum_money(distance):
    """Return the subway fare in yuan for a journey of ``distance`` meters.

    Fractional kilometers are rounded up (ceiling rounding).

    Args:
        distance: travelled distance in meters.

    Returns:
        int: fare in yuan.
    """
    _validate_distance(distance)
    kilometers = math.ceil(distance / 1000)
    if kilometers <= 6:
        return 3
    if kilometers <= 12:
        return 4
    if kilometers < 22:
        return 5
    if kilometers <= 32:
        return 6
    return 6 + math.ceil((kilometers - 32) / 20)


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Uses roughly 1.5 minutes per kilometer plus about 5 minutes per transfer.

    Args:
        distance: travelled distance in meters.
        transfer_count: number of transfers.

    Returns:
        float: estimated travel time in minutes.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    return (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
