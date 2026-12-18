"""Fare and travel time calculation for the Beijing Subway.

Fare structure:
    0 - 6 km    : 3 yuan
    6 - 12 km   : 4 yuan
    12 - 22 km  : 5 yuan
    22 - 32 km  : 6 yuan
    > 32 km     : 6 yuan + 1 yuan for every started 20 km beyond 32 km
Fractional distances are rounded up (ceiling) to the next kilometer before
the tier lookup, so for example 6.2 km is charged as 7 km (4 yuan).
"""

import math

# (upper limit in kilometers inclusive, fare in yuan) for distances up to 32 km.
FARE_TIERS_KM = [
    (6, 3),
    (12, 4),
    (22, 5),
    (32, 6),
]
EXTENSION_START_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_PRICE_YUAN = 1

AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MINUTES = 5.0


def _validate_distance(distance: float) -> float:
    """Validate a distance value in meters and return it as a float."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("Distance must be a number of meters")
    if not math.isfinite(distance):
        raise ValueError("Distance must be a finite number")
    if distance < 0:
        raise ValueError("Distance must be non-negative")
    return float(distance)


def Sum_money(distance: float) -> int:
    """Calculate the subway fare for a travelled distance.

    Args:
        distance: Travelled distance in meters.

    Returns:
        Fare in yuan (integer). A zero distance is charged the base fare of 3 yuan.

    Raises:
        TypeError: if distance is not a number.
        ValueError: if distance is negative or not finite.
    """
    value = _validate_distance(distance)

    # Ceiling rounding to whole kilometers (any fractional part counts as a full km).
    km = math.ceil(value / 1000.0)
    if km <= 0:
        return FARE_TIERS_KM[0][1]

    for limit_km, fare in FARE_TIERS_KM:
        if km <= limit_km:
            return fare

    # Beyond 32 km: each started 20 km adds 1 yuan.
    extra_km = km - EXTENSION_START_KM
    extra_steps = (extra_km + EXTENSION_STEP_KM - 1) // EXTENSION_STEP_KM
    return FARE_TIERS_KM[-1][1] + extra_steps * EXTENSION_PRICE_YUAN


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate travel time in minutes.

    The estimate uses an average operating speed plus a fixed penalty per transfer.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line changes on the route.

    Returns:
        Estimated travel time in minutes, rounded to two decimals.

    Raises:
        TypeError: if distance or transfer_count has an invalid type.
        ValueError: if distance is negative or transfer_count is negative.
    """
    value = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")

    riding_minutes = (value / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    transfer_minutes = transfer_count * TRANSFER_TIME_MINUTES
    return round(riding_minutes + transfer_minutes, 2)
