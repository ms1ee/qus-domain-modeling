"""Fare and travel time calculation for the Beijing Subway.

Fare structure (distance rounded up to whole kilometers):
    0-6 km    : 3 yuan
    6-12 km   : 4 yuan
    12-22 km  : 5 yuan
    22-32 km  : 6 yuan
    > 32 km   : 6 yuan + 1 yuan for every full further 20 km
"""

import math
from typing import List

try:
    from .models import FareRule
except ImportError:  # imported as a top-level module (src/ on sys.path)
    from models import FareRule

#: Average operating speed of the subway, in km/h.
AVERAGE_SPEED_KMH = 35.0

#: Average time lost per line change, in minutes.
TRANSFER_TIME_MINUTES = 5.0

#: Ordered fare tiers. The last tier carries the over-32-km extension rule.
FARE_RULES: List[FareRule] = [
    FareRule(min_distance_km=0.0, max_distance_km=6.0, fare_yuan=3, extension_km_per_yuan=0),
    FareRule(min_distance_km=6.0, max_distance_km=12.0, fare_yuan=4, extension_km_per_yuan=0),
    FareRule(min_distance_km=12.0, max_distance_km=22.0, fare_yuan=5, extension_km_per_yuan=0),
    FareRule(min_distance_km=22.0, max_distance_km=32.0, fare_yuan=6, extension_km_per_yuan=20),
]


class InvalidInputError(TypeError, ValueError):
    """Invalid argument to a fare or time calculation.

    Subclasses both TypeError (wrong type) and ValueError (bad value), so that
    callers may catch either.
    """


def get_fare_rules() -> List[FareRule]:
    """Return a copy of the fare table."""
    return [FareRule(r.min_distance_km, r.max_distance_km, r.fare_yuan,
                     r.extension_km_per_yuan) for r in FARE_RULES]


def _validate_number(value, name: str) -> None:
    """Raise InvalidInputError for non-numeric, NaN, infinite or negative values."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InvalidInputError(f"{name} must be a number, got {type(value).__name__}")
    if math.isnan(value) or math.isinf(value):
        raise InvalidInputError(f"{name} must be a finite number")
    if value < 0:
        raise InvalidInputError(f"{name} must not be negative")


def _validate_distance(distance: float) -> None:
    """Validate a distance in meters."""
    _validate_number(distance, "distance")


def Sum_money(distance: float) -> int:
    """Calculate the subway fare for a travelled distance.

    Distances are rounded up to whole kilometers (ceiling) before the tier
    lookup. Beyond 32 km, one extra yuan is added for every complete 20 km.

    Args:
        distance: Travelled distance in meters.

    Returns:
        The fare in whole yuan.

    Raises:
        InvalidInputError: If ``distance`` is not a finite non-negative number
            (it is both a TypeError and a ValueError).
    """
    _validate_distance(distance)

    kilometers = math.ceil(distance / 1000.0)  # ceiling rounding of kilometers

    for rule in FARE_RULES:
        if kilometers <= rule.max_distance_km:
            return rule.fare_yuan

    last_rule = FARE_RULES[-1]
    extra_km = kilometers - int(last_rule.max_distance_km)
    steps = extra_km // last_rule.extension_km_per_yuan  # complete 20 km blocks only
    return last_rule.fare_yuan + steps


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate the travel time of a route in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line changes on the route.

    Returns:
        Estimated travel time in minutes, rounded to two decimals.

    Raises:
        InvalidInputError: If the arguments are invalid (it is both a
            TypeError and a ValueError).
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise InvalidInputError("transfer_count must be an integer")
    if transfer_count < 0:
        raise InvalidInputError("transfer_count must not be negative")

    travel_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    transfer_minutes = transfer_count * TRANSFER_TIME_MINUTES
    return round(travel_minutes + transfer_minutes, 2)
