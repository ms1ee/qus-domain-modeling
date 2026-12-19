"""Fare calculation for the Beijing Subway.

Fare structure (distance in kilometers, fractional kilometers rounded up):
  * 0 - 6 km    : 3 yuan
  * 6 - 12 km   : 4 yuan
  * 12 - 22 km  : 5 yuan
  * 22 - 32 km  : 6 yuan
  * over 32 km  : 6 yuan plus 1 yuan for every further 20 km (or part thereof)

Also provides a simple travel-time estimate used in route reports.
"""

from __future__ import annotations

import math
from decimal import Decimal
from numbers import Real

# (tier upper bound in whole kilometers, inclusive, fare in yuan)
FARE_TIERS = [(6, 3), (12, 4), (22, 5), (32, 6)]
EXTENSION_START_KM = 32
EXTENSION_STEP_KM = 20

AVERAGE_SPEED_KMH = 35.0        # average in-vehicle speed
TRANSFER_TIME_MIN = 4.0         # average time spent per transfer


def _to_meters(distance) -> float:
    """Validate a distance in meters and return it as a float."""
    if isinstance(distance, bool):
        raise ValueError("distance must be a number of meters")
    if isinstance(distance, Decimal):
        distance = float(distance)
    if not isinstance(distance, Real):
        raise ValueError("distance must be a number of meters")
    value = float(distance)
    if math.isnan(value) or math.isinf(value):
        raise ValueError("distance must be a finite number")
    if value < 0:
        raise ValueError("distance must not be negative")
    return value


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
    meters = _to_meters(distance)
    km = _ceil_kilometers(meters)
    for upper_km, fare in FARE_TIERS:
        if km <= upper_km:
            return fare

    extra_steps = int(math.ceil((km - EXTENSION_START_KM) / EXTENSION_STEP_KM))
    return FARE_TIERS[-1][1] + extra_steps


def calculate_estimated_time(distance, transfer_count) -> float:
    """Estimate the travel time in minutes.

    ``distance`` is in meters; ``transfer_count`` is the number of line changes.
    """
    meters = _to_meters(distance)
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    in_vehicle = (meters / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return round(in_vehicle + transfer_count * TRANSFER_TIME_MIN, 2)
