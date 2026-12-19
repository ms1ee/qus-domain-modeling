"""Fare calculation following the Beijing Subway fare structure.

Fare tiers are applied to the exact travelled distance in kilometers.
Intervals are left-closed and right-open, so a distance exactly on a boundary
is charged at the next higher tier:

* [0, 6) km      : 3 yuan
* [6, 12) km     : 4 yuan
* [12, 22) km    : 5 yuan
* [22, 32) km    : 6 yuan
* [32, ...) km   : 7 yuan at 32 km, plus 1 yuan for every further 20 km
                   (8 yuan from 52 km, 9 yuan from 72 km, ...)
"""

import math
from dataclasses import dataclass
from typing import List

METERS_PER_KILOMETER = 1000.0
MINUTES_PER_KILOMETER = 1.5
MINUTES_PER_TRANSFER = 5.0


@dataclass(frozen=True)
class FareRule:
    """A fare tier covering kilometers in [min_distance_km, max_distance_km).

    Attributes:
        min_distance_km: Inclusive lower bound in kilometers.
        max_distance_km: Exclusive upper bound in kilometers.
        fare: Fare in yuan for the tier.
    """

    min_distance_km: float
    max_distance_km: float
    fare: int


FARE_RULES: List[FareRule] = [
    FareRule(0.0, 6.0, 3),
    FareRule(6.0, 12.0, 4),
    FareRule(12.0, 22.0, 5),
    FareRule(22.0, 32.0, 6),
]

EXTENDED_START_KM = 32.0
EXTENDED_START_FARE = 7
EXTENDED_INTERVAL_KM = 20.0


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

    km = distance / METERS_PER_KILOMETER
    for rule in FARE_RULES:
        if rule.min_distance_km <= km < rule.max_distance_km:
            return rule.fare

    steps = math.floor((km - EXTENDED_START_KM) / EXTENDED_INTERVAL_KM)
    return EXTENDED_START_FARE + steps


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
