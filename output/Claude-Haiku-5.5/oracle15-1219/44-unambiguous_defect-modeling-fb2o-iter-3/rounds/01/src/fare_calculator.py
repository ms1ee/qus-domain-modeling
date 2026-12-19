"""Fare and travel-time calculation for the Beijing Subway.

Fare structure (distances in meters, tiers are [min, max)):
    0 - 6 km      : 3 yuan
    6 - 12 km     : 4 yuan
    12 - 22 km    : 5 yuan
    22 - 32 km    : 6 yuan
    over 32 km    : 7 yuan, plus 1 yuan for every further 20 km
Fractional meters are rounded up to the next whole meter before tier lookup.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Tuple


@dataclass(frozen=True)
class FareRule:
    """One fare tier.

    Attributes:
        min_distance_meters: Inclusive lower bound of the tier.
        max_distance_meters: Exclusive upper bound of the tier (inf for open-ended).
        base_fare: Fare in yuan at the lower bound of the tier.
        increment_amount: Yuan added for every full interval beyond the lower bound.
        increment_interval_meters: Length of the increment interval in meters (0 = none).
    """

    min_distance_meters: float
    max_distance_meters: float
    base_fare: int
    increment_amount: int = 0
    increment_interval_meters: float = 0.0


FARE_RULES: Tuple[FareRule, ...] = (
    FareRule(0, 6000, 3),
    FareRule(6000, 12000, 4),
    FareRule(12000, 22000, 5),
    FareRule(22000, 32000, 6),
    FareRule(32000, math.inf, 7, 1, 20000),
)

AVERAGE_SPEED_KMH: float = 35.0   # average commercial speed of subway trains
BOARDING_MINUTES: float = 3.0     # fixed time for entering and waiting for the train
TRANSFER_MINUTES: float = 5.0     # walking and waiting time per line change


def find_fare_rule(meters: int) -> FareRule:
    """Return the fare tier that applies to a whole-meter distance.

    Raises:
        ValueError: If no tier matches (only possible for negative input).
    """
    for rule in FARE_RULES:
        if rule.min_distance_meters <= meters < rule.max_distance_meters:
            return rule
    raise ValueError(f"No fare rule applies to distance {meters} m")


def Sum_money(distance: float) -> int:
    """Calculate the subway fare in yuan for a travel distance.

    Args:
        distance: Travel distance in meters (int or float, non-negative).

    Returns:
        The fare in yuan. Zero distance yields 0 yuan.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative, NaN, or infinite.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must not be negative")
    if distance == 0:
        return 0

    meters = math.ceil(distance)  # round fractional meters up
    rule = find_fare_rule(meters)
    fare = rule.base_fare
    if rule.increment_amount > 0 and rule.increment_interval_meters > 0:
        steps = int((meters - rule.min_distance_meters) // rule.increment_interval_meters)
        fare += steps * rule.increment_amount
    return fare


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate the travel time in minutes.

    The estimate is the boarding overhead (only for a real trip), plus the
    in-train time at the average commercial speed, plus a fixed walking/waiting
    time per transfer. A zero-distance trip without transfers takes zero time.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of line changes.

    Returns:
        Estimated travel time in minutes, rounded to two decimals.

    Raises:
        ValueError: If distance or transfer_count is negative.
    """
    if distance < 0:
        raise ValueError("distance must not be negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    if distance == 0 and transfer_count == 0:
        return 0.0
    in_train = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = BOARDING_MINUTES + in_train + transfer_count * TRANSFER_MINUTES
    return round(total, 2)
