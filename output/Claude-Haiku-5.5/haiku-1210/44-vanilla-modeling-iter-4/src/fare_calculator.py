"""Beijing Subway fare calculation.

Fare structure (left-closed, right-open intervals, distances in meters):
    [0, 6000)          -> 3 yuan
    [6000, 12000)      -> 4 yuan
    [12000, 22000)     -> 5 yuan
    [22000, 32000)     -> 6 yuan
    [32000, ...)       -> 7 yuan, plus 1 yuan for every further 20 km
                          (e.g. [52000, 72000) -> 8 yuan)

Fractional distances are rounded up to the next whole meter before the
tier lookup.
"""

import math

# Travel-time model used for estimates (minutes).
MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0

# (min_meters inclusive, max_meters exclusive, fare yuan)
BASE_FARE_TIERS = (
    (0, 6000, 3),
    (6000, 12000, 4),
    (12000, 22000, 5),
    (22000, 32000, 6),
)
EXTENDED_START_M = 32000
EXTENDED_BASE_FARE = 7
EXTENDED_STEP_M = 20000
EXTENDED_STEP_FARE = 1


def Sum_money(distance):
    """Compute the subway fare for a travelled distance.

    Args:
        distance: Travelled distance in meters (int or float). Fractions are
            rounded up to the next whole meter.

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If distance is not a real number.
        ValueError: If distance is NaN, infinite or negative.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    value = float(distance)
    if math.isnan(value) or math.isinf(value):
        raise ValueError("distance must be a finite number")
    if value < 0:
        raise ValueError("distance must not be negative")

    meters = math.ceil(value)
    for low, high, fare in BASE_FARE_TIERS:
        if low <= meters < high:
            return fare
    return EXTENDED_BASE_FARE + (meters - EXTENDED_START_M) // EXTENDED_STEP_M * EXTENDED_STEP_FARE


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers.

    Returns:
        float: Estimated time in minutes (about 1.5 min/km plus 5 min per transfer).

    Raises:
        ValueError: If distance or transfer_count is negative.
    """
    if distance < 0:
        raise ValueError("distance must not be negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    return (float(distance) / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
