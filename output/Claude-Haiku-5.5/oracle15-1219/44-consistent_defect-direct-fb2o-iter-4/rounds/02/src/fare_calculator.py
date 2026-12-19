"""Fare and travel-time calculation for the Beijing Subway.

Distances are rounded UP to whole kilometres (any fraction enters the next
kilometre). Tier boundaries follow the PRD examples:

    0  - 6  km  : 3 yuan    (6000 m is 3 yuan)
    7  - 12 km  : 4 yuan    (12000 m is 4 yuan)
    13 - 21 km  : 5 yuan    (21000 m is 5 yuan)
    22 - 32 km  : 6 yuan    (22000 m and 32000 m are 6 yuan)
    > 32 km     : 6 yuan + 1 yuan per additional 20 km
                  (32001-52000 m: 7 yuan, 52001-72000 m: 8 yuan, ...)
"""

import math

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

    # Ceiling rounding to whole kilometres.
    km = math.ceil(distance / 1000)

    if km <= 6:
        return 3
    if km <= 12:
        return 4
    if km < 22:
        return 5
    if km <= MAX_STANDARD_KM:
        return MAX_STANDARD_FARE
    return MAX_STANDARD_FARE + math.ceil((km - MAX_STANDARD_KM) / EXTENDED_STEP_KM)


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
