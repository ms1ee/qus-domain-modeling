"""Fare and travel time calculation for Beijing Subway trips.

Fare structure (distances are compared in whole meters after ceiling
rounding of fractional distances):

    0 - 6 km          : 3 yuan   (6000 m itself is charged 3 yuan)
    6 - 12 km         : 4 yuan   (12000 m itself is charged 4 yuan)
    12 - 22 km        : 5 yuan   (22000 m itself is charged 6 yuan)
    22 - 32 km        : 6 yuan
    over 32 km        : 6 yuan + 1 yuan for every further 20 km
                        (32-52 km: 7 yuan, 52-72 km: 8 yuan, ...)
"""

import math

BASE_FARE_YUAN = 3
BOUNDARY_BASIC_M = 6000
BOUNDARY_PROGRESSIVE_1_M = 12000
BOUNDARY_PROGRESSIVE_2_M = 22000
BOUNDARY_PROGRESSIVE_3_M = 32000
EXTENDED_STEP_M = 20000

MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def _validate_meters(distance):
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if not math.isfinite(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must not be negative")


def Sum_money(distance):
    """Calculate the subway fare for a distance.

    Args:
        distance: Travelled distance in meters (int or float).

    Returns:
        Fare in yuan (int).

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative or not finite.
    """
    _validate_meters(distance)
    # Ceiling rounding of fractional meters so that any fraction enters the next unit.
    meters = math.ceil(distance)

    if meters <= BOUNDARY_BASIC_M:
        return BASE_FARE_YUAN
    if meters <= BOUNDARY_PROGRESSIVE_1_M:
        return 4
    if meters < BOUNDARY_PROGRESSIVE_2_M:
        return 5
    if meters <= BOUNDARY_PROGRESSIVE_3_M:
        return 6
    extra = meters - BOUNDARY_PROGRESSIVE_3_M
    return 6 + math.ceil(extra / EXTENDED_STEP_M)


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line transfers.

    Returns:
        Estimated travel time in minutes (float), about 1.5 min per km plus
        about 5 min per transfer.

    Raises:
        TypeError / ValueError: On invalid input.
    """
    _validate_meters(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    kilometers = distance / 1000.0
    return float(kilometers * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER)
