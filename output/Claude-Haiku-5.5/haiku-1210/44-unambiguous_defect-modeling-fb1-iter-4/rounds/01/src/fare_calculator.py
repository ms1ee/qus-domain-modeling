"""Fare calculation based on the Beijing Subway fare structure.

Fare tiers (distance in meters):
    Basic        [0, 6000)        3 yuan
    Progressive  [6000, 12000)    4 yuan
    Progressive  [12000, 22000)   5 yuan
    Progressive  [22000, 32000)   6 yuan
    Extended     [32000, 52000]   7 yuan
    Extended     (52000, ...)     +1 yuan for every further 20 km block (rounded up)
"""

import math
from dataclasses import dataclass
from typing import List, Optional

from models import FareCalculationError


@dataclass(frozen=True)
class FareRule:
    """One fare tier.

    Attributes:
        tierName: Human readable tier name.
        minDistanceMeters: Inclusive lower bound of the tier.
        maxDistanceMeters: Exclusive upper bound, or None for an open tier.
        baseFare: Fare charged at the lower bound of the tier.
        incrementDistanceKm: Length of each extra block (0 if none).
        incrementFare: Extra yuan charged per increment block.
    """

    tierName: str
    minDistanceMeters: int
    maxDistanceMeters: Optional[int]
    baseFare: int
    incrementDistanceKm: int
    incrementFare: int


FARE_RULES: List[FareRule] = [
    FareRule("Basic", 0, 6000, 3, 0, 0),
    FareRule("Progressive", 6000, 12000, 4, 0, 0),
    FareRule("Progressive", 12000, 22000, 5, 0, 0),
    FareRule("Progressive", 22000, 32000, 6, 0, 0),
    FareRule("Extended", 32000, None, 7, 20, 1),
]


def _validate_distance(distance: object) -> int:
    """Validate a distance in meters and round fractional meters up.

    Raises:
        FareCalculationError: If the distance is not a finite, non-negative number.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise FareCalculationError("Distance must be a number of meters")
    value = float(distance)
    if math.isnan(value) or math.isinf(value):
        raise FareCalculationError("Distance must be a finite number")
    if value < 0:
        raise FareCalculationError("Distance cannot be negative")
    return math.ceil(value)


def _fare_for_rule(rule: FareRule, meters: int) -> int:
    """Compute the fare for a distance that falls inside ``rule``.

    For the extended tier, the first 32-52 km band is charged the base fare
    (7 yuan). Every further started 20 km block adds ``incrementFare``.
    """
    if rule.incrementFare <= 0 or rule.incrementDistanceKm <= 0:
        return rule.baseFare
    if meters <= rule.minDistanceMeters:
        return rule.baseFare
    block_meters = rule.incrementDistanceKm * 1000
    # The first block (32-52 km) is included in the base fare, so subtract one.
    blocks_beyond_first = math.ceil((meters - rule.minDistanceMeters) / block_meters) - 1
    return rule.baseFare + max(0, blocks_beyond_first) * rule.incrementFare


def Sum_money(distance: float) -> int:
    """Return the subway fare in yuan for a travelled distance.

    Args:
        distance: Travelled distance in meters.

    Returns:
        The fare in whole yuan.

    Raises:
        FareCalculationError: If the distance is invalid.
    """
    meters = _validate_distance(distance)
    for rule in FARE_RULES:
        if rule.maxDistanceMeters is None or meters < rule.maxDistanceMeters:
            return _fare_for_rule(rule, meters)
    raise FareCalculationError(f"No fare rule matches distance {meters} m")


class FareCalculator:
    """Object wrapper around the fare rules for programmatic use."""

    roundingRule: str = (
        "distance rounded up to whole meters; extended-tier increments "
        "rounded up per 20 km block beyond the first 52 km"
    )

    def __init__(self) -> None:
        self.rules: List[FareRule] = list(FARE_RULES)

    def calculate(self, distance: float) -> int:
        """Return the fare in yuan for ``distance`` meters."""
        return Sum_money(distance)


AVERAGE_SPEED_KMH: float = 35.0
BOARDING_MINUTES: float = 2.0
TRANSFER_MINUTES: float = 5.0


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate travel time in minutes.

    The estimate combines riding time at an average subway speed, a fixed
    boarding allowance, and a walking/waiting allowance per transfer.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        Estimated travel time in minutes, rounded to one decimal place.

    Raises:
        FareCalculationError: If the distance or transfer count is negative.
    """
    meters = float(distance)
    if meters < 0 or math.isnan(meters):
        raise FareCalculationError("Distance cannot be negative")
    if transfer_count < 0:
        raise FareCalculationError("Transfer count cannot be negative")
    ride_minutes = meters / 1000.0 / AVERAGE_SPEED_KMH * 60.0
    total = BOARDING_MINUTES + ride_minutes + transfer_count * TRANSFER_MINUTES
    return round(total, 1)
