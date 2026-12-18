"""Beijing Subway fare and travel-time calculation.

Fare structure (distance rounded up to the next whole kilometer first):
  0-6 km   : 3 yuan
  6-12 km  : 4 yuan
  12-22 km : 5 yuan
  22-32 km : 6 yuan
  > 32 km  : 6 yuan + 1 yuan for every complete 20 km beyond 32 km
"""

from __future__ import annotations

import math

# (upper bound in km, fare in yuan), in ascending order of distance.
FARE_TIERS: list[tuple[int, int]] = [(6, 3), (12, 4), (22, 5), (32, 6)]
EXTENSION_STEP_KM = 20
EXTENSION_FARE_YUAN = 1

AVERAGE_SPEED_KMH = 35.0      # average operating speed including station dwell
TRANSFER_WAIT_MIN = 5.0       # average time spent per line transfer


def _check_number(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be a number, got {type(value).__name__}")
    if math.isnan(value) or math.isinf(value):
        raise ValueError(f"{name} must be a finite number")
    return float(value)


def Sum_money(distance: float) -> int:
    """Calculate the subway fare in yuan for a trip of `distance` meters.

    The distance is converted to kilometers and rounded up (ceiling) so that
    fractional kilometers are charged as a full kilometer before tier lookup.
    Beyond 32 km, every complete 20 km adds 1 yuan.
    A distance of 0 falls in the base 0-6 km tier and costs 3 yuan.

    Args:
        distance: travelled distance in meters (non-negative).

    Returns:
        The fare in whole yuan.

    Raises:
        TypeError: if distance is not a number.
        ValueError: if distance is negative or not finite.
    """
    value = _check_number(distance, "distance")
    if value < 0:
        raise ValueError("distance must not be negative")

    km = math.ceil(value / 1000.0)
    for upper_km, fare in FARE_TIERS:
        if km <= upper_km:
            return fare

    base_km, base_fare = FARE_TIERS[-1]
    extra_km = km - base_km
    extra_steps = extra_km // EXTENSION_STEP_KM
    return base_fare + extra_steps * EXTENSION_FARE_YUAN


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate the travel time in minutes.

    Args:
        distance: travelled distance in meters.
        transfer_count: number of line transfers along the route.

    Returns:
        Estimated travel time in minutes.
    """
    value = _check_number(distance, "distance")
    if value < 0:
        raise ValueError("distance must not be negative")
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")

    travel_min = (value / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    transfer_min = transfer_count * TRANSFER_WAIT_MIN
    return travel_min + transfer_min
