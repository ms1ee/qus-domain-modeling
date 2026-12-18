"""Fare and travel time calculation for the Beijing Subway.

Fare structure:
    0 - 6 km    : 3 yuan
    6 - 12 km   : 4 yuan
    12 - 22 km  : 5 yuan
    22 - 32 km  : 6 yuan
    > 32 km     : 6 yuan + 1 yuan for every further (or fractional) 20 km
Fractional meters are rounded up (ceiling) before the tier lookup.
"""

import math

# (upper limit in meters, fare in yuan), applied in order for distances up to 32 km.
FARE_TIERS = [
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
]
EXTENSION_START_METERS = 32000
EXTENSION_STEP_METERS = 20000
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
        Fare in yuan (integer).

    Raises:
        TypeError: if distance is not a number.
        ValueError: if distance is negative or not finite.
    """
    value = _validate_distance(distance)
    if value == 0:
        return 0

    # Ceiling rounding of fractional meters.
    meters = math.ceil(value)

    for limit, fare in FARE_TIERS:
        if meters <= limit:
            return fare

    extra_steps = math.ceil((meters - EXTENSION_START_METERS) / EXTENSION_STEP_METERS)
    return FARE_TIERS[-1][1] + extra_steps * EXTENSION_PRICE_YUAN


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
