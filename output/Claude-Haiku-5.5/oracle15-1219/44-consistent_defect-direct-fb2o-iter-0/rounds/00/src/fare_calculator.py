"""Beijing Subway fare calculation.

Fare structure (left-closed, right-open intervals; a distance that reaches a
threshold is charged at the fare of the tier it enters):

    0 m     <= d < 6000 m     : 3 yuan  (basic tier)
    6000 m  <= d < 12000 m    : 4 yuan
    12000 m <= d < 22000 m    : 5 yuan
    22000 m <= d <= 32000 m   : 6 yuan
    d > 32000 m               : 6 yuan + 1 yuan per additional 20 km
                                (32-52 km: 7 yuan, 52-72 km: 8 yuan, ...)

Distances are rounded up to the next whole meter before the lookup.
"""

import math

BASIC_FARE = 3
# (threshold in meters, fare charged once the threshold is reached), ascending.
TIER_THRESHOLDS = ((6000, 4), (12000, 5), (22000, 6))
EXTENSION_THRESHOLD_M = 32000
EXTENSION_BASE_FARE = 6
EXTENSION_STEP_M = 20000

MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def _to_meters(distance):
    """Validate a distance and round it up to a whole number of meters.

    Args:
        distance: Distance in meters (int or float).

    Returns:
        int: The distance rounded up (ceiling) to whole meters.

    Raises:
        TypeError: If distance is not a real number.
        ValueError: If distance is negative, NaN or infinite.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    value = float(distance)
    if math.isnan(value) or math.isinf(value):
        raise ValueError("distance must be a finite number")
    if value < 0:
        raise ValueError("distance must not be negative")
    return math.ceil(value)


def Sum_money(distance):
    """Calculate the subway fare for a travelled distance.

    Args:
        distance: Travelled distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If distance is not numeric.
        ValueError: If distance is negative or not finite.
    """
    meters = _to_meters(distance)
    fare = BASIC_FARE
    for threshold, tier_fare in TIER_THRESHOLDS:
        if meters >= threshold:
            fare = tier_fare
    if meters > EXTENSION_THRESHOLD_M:
        extra = meters - EXTENSION_THRESHOLD_M
        fare = EXTENSION_BASE_FARE + math.ceil(extra / EXTENSION_STEP_M)
    return fare


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time of a trip.

    Uses about 1.5 minutes per kilometer plus about 5 minutes per transfer.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers.

    Returns:
        float: Estimated travel time in minutes, rounded to two decimals.

    Raises:
        TypeError: If the arguments are not numeric.
        ValueError: If a value is negative or not finite.
    """
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    value = float(distance)
    if math.isnan(value) or math.isinf(value) or value < 0:
        raise ValueError("distance must be a non-negative finite number")
    kilometers = value / 1000.0
    minutes = kilometers * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
    return round(minutes, 2)
