"""Fare and travel-time calculation for the Beijing Subway.

Fare structure (distances in meters, boundaries follow the PRD examples):
    * up to 6 km           -> 3 yuan
    * over 6 km to 12 km   -> 4 yuan
    * over 12 km to 22 km  -> 5 yuan
    * 22 km to 32 km       -> 6 yuan
    * over 32 km           -> 6 yuan + 1 yuan per 20 km (left-closed tiers):
      32-52 km: 7 yuan, 52-72 km: 8 yuan, ...
Fractional meters are rounded up before the tier lookup.
"""

import math


BASIC_FARE_YUAN = 3
EXTENDED_START_METERS = 32000
EXTENDED_STEP_METERS = 20000
MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def Sum_money(distance):
    """Calculate the subway fare for a travelled distance.

    Args:
        distance: Travelled distance in meters (int or float). Fractional values
            are rounded up.

    Returns:
        int: The fare in yuan.

    Raises:
        TypeError: If ``distance`` is not numeric.
        ValueError: If ``distance`` is negative or not finite.
    """
    if isinstance(distance, bool):
        raise TypeError("distance must be a number, not bool")
    try:
        value = float(distance)
    except (TypeError, ValueError) as exc:
        raise TypeError(f"distance must be a number, got {distance!r}") from exc
    if math.isnan(value) or math.isinf(value):
        raise ValueError("distance must be a finite number")
    if value < 0:
        raise ValueError("distance must not be negative")

    meters = math.ceil(value)
    if meters <= 6000:
        return 3
    if meters <= 12000:
        return 4
    if meters < 22000:
        return 5
    if meters <= EXTENDED_START_METERS:
        return 6
    # Extended tier: each completed 20 km beyond 32 km adds 1 yuan.
    # Tiers are left-closed: 32001-51999 m -> 7 yuan, 52000-71999 m -> 8 yuan.
    return 6 + (meters - EXTENDED_START_METERS) // EXTENDED_STEP_METERS + 1


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers.

    Returns:
        float: Estimated time in minutes (about 1.5 min per km plus 5 min per transfer).

    Raises:
        ValueError: If the distance or transfer count is negative.
    """
    if distance < 0:
        raise ValueError("distance must not be negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    return (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
