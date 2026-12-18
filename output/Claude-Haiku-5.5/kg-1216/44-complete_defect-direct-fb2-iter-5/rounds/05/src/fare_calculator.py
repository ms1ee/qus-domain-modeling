"""Fare and travel time calculation for the Beijing Subway.

Fare structure (distances are rounded up to whole meters for tier lookup):
    0 km        : 0 yuan   (no travel)
    0 - 6 km    : 3 yuan   (0 < distance <= 6 km)
    6 - 12 km   : 4 yuan   (6 km < distance <= 12 km)
    12 - 22 km  : 5 yuan   (12 km < distance <= 22 km)
    22 - 32 km  : 6 yuan   (22 km < distance <= 32 km)
    > 32 km     : 6 yuan + 1 yuan for every 20 km (or part thereof) beyond 32 km,
                  counted as floor((distance - 32 km) / 20 km) + 1.
"""

import math

# Upper-inclusive tier limits in meters: distances up to the limit get the fare.
TIER_LIMITS_M = [
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
]
EXTENSION_START_M = 32000
EXTENSION_STEP_M = 20000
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
        Fare in yuan (integer). A zero distance costs nothing.

    Raises:
        TypeError: if distance is not a number.
        ValueError: if distance is negative or not finite.
    """
    value = _validate_distance(distance)
    if value == 0:
        return 0

    # Ceiling rounding of fractional meters before the tier lookup.
    meters = math.ceil(value)

    for limit, fare in TIER_LIMITS_M:
        if meters <= limit:
            return fare

    extra_steps = (meters - EXTENSION_START_M - 1) // EXTENSION_STEP_M + 1
    return TIER_LIMITS_M[-1][1] + extra_steps * EXTENSION_PRICE_YUAN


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
