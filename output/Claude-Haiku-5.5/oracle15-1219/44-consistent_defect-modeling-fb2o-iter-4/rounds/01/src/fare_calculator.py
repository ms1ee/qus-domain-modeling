"""Fare calculation following the Beijing Subway fare structure.

Fare tiers (distance in whole kilometers after ceiling rounding of the
travelled meters). Intervals are left-closed and right-open, so a distance
exactly on a boundary is charged at the next higher tier:

* [0, 6) km      : 3 yuan
* [6, 12) km     : 4 yuan
* [12, 22) km    : 5 yuan
* [22, 32) km    : 6 yuan
* [32, ...) km   : 7 yuan at 32 km, plus 1 yuan for every further 20 km
                   (i.e. 8 yuan from 52 km, 9 yuan from 72 km, ...)

Fractional distances are rounded up to the next whole kilometer before the
tier is looked up.
"""

import math
from dataclasses import dataclass
from typing import List

METERS_PER_KILOMETER = 1000.0
_ROUNDING_DECIMALS = 6
MINUTES_PER_KILOMETER = 1.5
MINUTES_PER_TRANSFER = 5.0


@dataclass(frozen=True)
class FareRule:
    """A fare tier covering whole kilometers in [min_distance_km, max_distance_km).

    Attributes:
        min_distance_km: Inclusive lower bound in kilometers.
        max_distance_km: Exclusive upper bound in kilometers.
        fare: Fare in yuan for the tier.
    """

    min_distance_km: int
    max_distance_km: int
    fare: int


FARE_RULES: List[FareRule] = [
    FareRule(0, 6, 3),
    FareRule(6, 12, 4),
    FareRule(12, 22, 5),
    FareRule(22, 32, 6),
]

EXTENDED_START_KM = 32
EXTENDED_START_FARE = 7
EXTENDED_INTERVAL_KM = 20


def _ceil_kilometers(distance_m: float) -> int:
    """Convert meters to whole kilometers, rounding fractions up."""
    km = round(distance_m / METERS_PER_KILOMETER, _ROUNDING_DECIMALS)
    return int(math.ceil(km))


def Sum_money(distance: float) -> int:
    """Return the subway fare in yuan for a travelled distance.

    Args:
        distance: Travelled distance in meters.

    Returns:
        Fare in yuan.

    Raises:
        TypeError: If the distance is not a real number.
        ValueError: If the distance is negative or NaN.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or distance < 0:
        raise ValueError("distance must be a non-negative number of meters")

    km = _ceil_kilometers(distance)
    for rule in FARE_RULES:
        if rule.min_distance_km <= km < rule.max_distance_km:
            return rule.fare

    return EXTENDED_START_FARE + (km - EXTENDED_START_KM) // EXTENDED_INTERVAL_KM


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate travel time in minutes.

    Uses about 1.5 minutes per kilometer plus about 5 minutes per transfer.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers.

    Returns:
        Estimated time in minutes.
    """
    if distance < 0 or transfer_count < 0:
        raise ValueError("distance and transfer count must be non-negative")
    return (distance / METERS_PER_KILOMETER) * MINUTES_PER_KILOMETER + transfer_count * MINUTES_PER_TRANSFER
