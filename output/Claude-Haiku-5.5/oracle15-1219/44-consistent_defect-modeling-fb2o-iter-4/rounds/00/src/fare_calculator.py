"""Fare calculation following the Beijing Subway fare structure.

Fare tiers (distance in kilometers, after ceiling rounding):

* 0-6 km      : 3 yuan
* 6-12 km     : 4 yuan
* 12-22 km    : 5 yuan
* 22-32 km    : 6 yuan
* over 32 km  : 6 yuan plus 1 yuan for every further 20 km (or part thereof)

Intervals are left-open and right-closed: a distance exactly on a boundary
(e.g. 6000 m) belongs to the lower tier, as in the official fare table.
Fractional distances are rounded up to the next whole kilometer.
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
    """A fare tier covering distances in (min_distance_km, max_distance_km].

    Attributes:
        min_distance_km: Exclusive lower bound in kilometers.
        max_distance_km: Inclusive upper bound in kilometers.
        fare: Base fare in yuan for the tier.
        extension_interval_km: Interval (km) for each extra yuan; 0 for flat tiers.
    """

    min_distance_km: float
    max_distance_km: float
    fare: int
    extension_interval_km: float = 0.0


FARE_RULES: List[FareRule] = [
    FareRule(0.0, 6.0, 3),
    FareRule(6.0, 12.0, 4),
    FareRule(12.0, 22.0, 5),
    FareRule(22.0, 32.0, 6),
]

EXTENDED_RULE = FareRule(32.0, float("inf"), 6, 20.0)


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
        if km <= rule.max_distance_km:
            return rule.fare

    rule = EXTENDED_RULE
    steps = math.ceil((km - rule.min_distance_km) / rule.extension_interval_km)
    return rule.fare + steps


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
