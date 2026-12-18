"""Fare calculation based on the Beijing Subway fare structure.

Fare tiers (distance in kilometers):
    [0, 6)     : 3 yuan
    [6, 12)    : 4 yuan
    [12, 22)   : 5 yuan
    [22, 32)   : 6 yuan
    [32, ...)  : 7 yuan, plus 1 yuan for every started 20 km beyond 32 km
"""

import math
from dataclasses import dataclass
from typing import List, Optional, Tuple

CURRENCY = "CNY"
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MINUTES = 5.0
BOARDING_TIME_MINUTES = 2.0


@dataclass(frozen=True)
class FareRule:
    """A distance band of the fare structure.

    Attributes:
        min_distance_km: Inclusive lower bound of the band.
        max_distance_km: Exclusive upper bound, or None for an open band.
        base_fare: Fare (yuan) at the lower bound of the band.
        increment_interval_km: For extended bands, one extra yuan is charged
            for every started interval of this length beyond the lower bound.
            None means the band has a flat fare.
    """

    min_distance_km: float
    max_distance_km: Optional[float]
    base_fare: int
    increment_interval_km: Optional[float] = None


FARE_RULES: Tuple[FareRule, ...] = (
    FareRule(0.0, 6.0, 3),
    FareRule(6.0, 12.0, 4),
    FareRule(12.0, 22.0, 5),
    FareRule(22.0, 32.0, 6),
    FareRule(32.0, None, 7, 20.0),
)


def get_fare_rules() -> List[FareRule]:
    """Return a copy of the fare rule table."""
    return list(FARE_RULES)


def _validate_distance(distance) -> None:
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must be non-negative")


def find_fare_rule(distance_km: float) -> FareRule:
    """Return the fare rule whose band contains ``distance_km``."""
    for rule in FARE_RULES:
        if distance_km >= rule.min_distance_km and (
                rule.max_distance_km is None or distance_km < rule.max_distance_km):
            return rule
    raise ValueError(f"No fare rule covers distance {distance_km} km")


def Sum_money(distance: float) -> int:
    """Calculate the subway fare in yuan for a distance given in meters.

    Boundary handling: a distance equal to a band's lower bound belongs to
    that band (e.g. 6000 m costs 4 yuan, 12000 m costs 5 yuan, 22000 m costs
    6 yuan, 32000 m costs 7 yuan). Extended-tier distances beyond 32 km are
    rounded up to whole 20 km intervals.

    Args:
        distance: Travel distance in meters (int or float).

    Returns:
        The fare in whole yuan.

    Raises:
        TypeError: if distance is not a number.
        ValueError: if distance is negative or not finite.
    """
    _validate_distance(distance)
    distance_km = distance / 1000.0
    rule = find_fare_rule(distance_km)
    fare = rule.base_fare
    if rule.increment_interval_km:
        over_km = distance_km - rule.min_distance_km
        if over_km > 0:
            intervals = math.ceil(round(over_km / rule.increment_interval_km, 9))
            fare += intervals
    return int(fare)


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate travel time in minutes from distance and transfer count.

    The estimate combines in-train travel at an average speed, a fixed
    transfer walking/waiting allowance per transfer, and a boarding allowance.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of line changes along the route.

    Returns:
        Estimated travel time in minutes, rounded to one decimal place.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    if distance == 0:
        return 0.0
    riding = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    minutes = riding + transfer_count * TRANSFER_TIME_MINUTES + BOARDING_TIME_MINUTES
    return round(minutes, 1)
