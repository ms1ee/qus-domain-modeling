"""Fare calculation for the Beijing Subway.

Fare structure:
    0-6 km    : 3 yuan
    6-12 km   : 4 yuan
    12-22 km  : 5 yuan
    22-32 km  : 6 yuan
    over 32 km: 6 yuan + 1 yuan per additional 20 km (or part thereof)

Distances are rounded up to whole kilometers before the tier lookup, so any
fractional distance is charged at the next full-kilometer tier.
"""

import math
from dataclasses import dataclass
from typing import List

AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MIN = 5.0
BASE_EXTENSION_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_FARE_PER_STEP = 1


@dataclass(frozen=True)
class FareRule:
    """A fare tier: distances in (min_distance_km, max_distance_km] cost ``fare``."""

    min_distance_km: int
    max_distance_km: int
    fare: int


#: Ordered fare tiers up to the base extension threshold.
FARE_RULES: List[FareRule] = [
    FareRule(0, 6, 3),
    FareRule(6, 12, 4),
    FareRule(12, 22, 5),
    FareRule(22, 32, 6),
]


def Sum_money(distance) -> int:
    """Return the fare in yuan for a travel distance in meters.

    Args:
        distance: Travel distance in meters (non-negative number).

    Returns:
        The fare amount in yuan.

    Raises:
        ValueError: If the distance is not a finite non-negative number.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError("Distance must be a number of meters")
    if not math.isfinite(distance) or distance < 0:
        raise ValueError("Distance must be a finite non-negative number")

    km = math.ceil(distance / 1000.0)  # round fractional kilometers up
    for rule in FARE_RULES:
        if km <= rule.max_distance_km:
            return rule.fare

    extra_steps = math.ceil((km - BASE_EXTENSION_KM) / EXTENSION_STEP_KM)
    return FARE_RULES[-1].fare + extra_steps * EXTENSION_FARE_PER_STEP


def calculate_estimated_time(distance, transfer_count) -> float:
    """Estimate travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        Estimated time in minutes, rounded to two decimals.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance < 0:
        raise ValueError("Distance must be a non-negative number of meters")
    if transfer_count < 0:
        raise ValueError("Transfer count must be non-negative")
    travel_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return round(travel_minutes + transfer_count * TRANSFER_TIME_MIN, 2)
