"""Fare calculation for the Beijing Subway.

Fare structure (distance in kilometers, fractional kilometers rounded up):
  * 0 - 6 km    : 3 yuan
  * 6 - 12 km   : 4 yuan
  * 12 - 22 km  : 5 yuan
  * 22 - 32 km  : 6 yuan
  * beyond 32 km: 6 yuan, plus 1 yuan for every full 20 km travelled beyond
                  32 km (the first increment applies at 52 km, the next at 72 km)

Also provides a simple travel-time estimate used in route reports.
"""

from __future__ import annotations

import math

# (tier upper bound in whole kilometers, inclusive, fare in yuan)
FARE_TIERS = [(6, 3), (12, 4), (22, 5), (32, 6)]
EXTENSION_START_KM = 32
EXTENSION_STEP_KM = 20

AVERAGE_SPEED_KMH = 35.0        # average in-vehicle speed
TRANSFER_TIME_MIN = 4.0         # average time spent per transfer


def _ceil_kilometers(distance_m: float) -> int:
    """Convert meters to kilometers and round up to a whole number.

    A small rounding step removes floating point noise such as 6000.0000001 m.
    """
    kilometers = round(distance_m / 1000.0, 6)
    return int(math.ceil(kilometers))


def Sum_money(distance) -> int:
    """Return the subway fare in yuan for a travel distance given in meters.

    Fractional kilometers are rounded up, so 6.2 km is charged as 7 km.
    Raises ValueError for negative or non-numeric distances.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must not be negative")

    km = _ceil_kilometers(distance)
    for upper_km, fare in FARE_TIERS:
        if km <= upper_km:
            return fare

    # Beyond 32 km: one extra yuan for every full 20 km travelled past 32 km.
    extra_steps = (km - EXTENSION_START_KM) // EXTENSION_STEP_KM
    return FARE_TIERS[-1][1] + extra_steps


def calculate_estimated_time(distance, transfer_count) -> float:
    """Estimate the travel time in minutes.

    ``distance`` is in meters; ``transfer_count`` is the number of line changes.
    """
    if distance < 0:
        raise ValueError("distance must not be negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    in_vehicle = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return round(in_vehicle + transfer_count * TRANSFER_TIME_MIN, 2)
