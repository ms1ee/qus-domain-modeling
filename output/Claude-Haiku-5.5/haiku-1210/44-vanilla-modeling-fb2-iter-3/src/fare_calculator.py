"""Beijing Subway fare calculation and travel time estimation.

Fare structure (left-closed, right-open intervals, distances in km):
    [0, 6)     -> 3 yuan
    [6, 12)    -> 4 yuan
    [12, 22)   -> 5 yuan
    [22, 32)   -> 6 yuan
    [32, ...)  -> 7 yuan, plus 1 yuan for every further 20 km
                  (32-52: 7, 52-72: 8, ...)
Fractional meters are rounded up (ceiling) to whole meters before the tier lookup.
"""

import math
from dataclasses import dataclass
from typing import List

ESTIMATED_MINUTES_PER_KM = 1.5
ESTIMATED_MINUTES_PER_TRANSFER = 5.0


@dataclass(frozen=True)
class FareRule:
    """A distance tier: [min_distance_m, max_distance_m) costs fare_yuan."""

    min_distance_m: float
    max_distance_m: float
    fare_yuan: int


# Basic and progressive tiers, expressed in meters.
FARE_RULES: List[FareRule] = [
    FareRule(0, 6000, 3),
    FareRule(6000, 12000, 4),
    FareRule(12000, 22000, 5),
    FareRule(22000, 32000, 6),
]
EXTENDED_START_M = 32000
EXTENDED_BASE_FARE = 7
EXTENDED_STEP_M = 20000


def Sum_money(distance: float) -> int:
    """Return the fare in yuan for a travel distance given in meters.

    Args:
        distance: travelled distance in meters (fractions are rounded up).

    Returns:
        int: fare in yuan.

    Raises:
        ValueError: if distance is negative or not a finite number.
    """
    if distance is None or not math.isfinite(distance) or distance < 0:
        raise ValueError(f"Invalid distance: {distance}")
    meters = math.ceil(distance)
    if meters < EXTENDED_START_M:
        for rule in FARE_RULES:
            if rule.min_distance_m <= meters < rule.max_distance_m:
                return rule.fare_yuan
        raise ValueError(f"No fare rule covers distance {distance}")
    # Extended tier: 7 yuan from 32 km, +1 yuan for every further 20 km.
    return EXTENDED_BASE_FARE + (meters - EXTENDED_START_M) // EXTENDED_STEP_M


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate travel time in minutes.

    Args:
        distance: travelled distance in meters.
        transfer_count: number of transfers.

    Returns:
        float: about 1.5 minutes per kilometre plus 5 minutes per transfer.
    """
    if distance < 0 or transfer_count < 0:
        raise ValueError("Distance and transfer count must be non-negative")
    return (distance / 1000.0) * ESTIMATED_MINUTES_PER_KM + transfer_count * ESTIMATED_MINUTES_PER_TRANSFER
