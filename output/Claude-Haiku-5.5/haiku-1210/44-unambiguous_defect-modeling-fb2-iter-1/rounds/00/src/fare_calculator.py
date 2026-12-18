"""Beijing Subway fare calculation.

Fare structure:
* 0 to 6 km (exclusive upper bound): 3 yuan
* 6 km to 12 km: 4 yuan (6000 m inclusive)
* 12 km to 22 km: 5 yuan (12000 m inclusive)
* 22 km to 32 km: 6 yuan (22000 m inclusive)
* 32 km and beyond: 7 yuan, plus 1 yuan for every further 20 km

Fractional distances are rounded up to the next whole meter before lookup.
"""

import math
from dataclasses import dataclass
from typing import Optional, Tuple

TRANSFER_TIME_MINUTES = 4.0
AVERAGE_SPEED_KMH = 35.0


@dataclass(frozen=True)
class FareRule:
    """A fare tier.

    Attributes:
        tier_name: Human readable tier name.
        min_distance_meters: Inclusive lower bound.
        max_distance_meters: Exclusive upper bound, or None for an open tier.
        base_fare_yuan: Fare at the lower bound of the tier.
        increment_per_20km_yuan: Extra yuan per full 20 km beyond the lower bound.
    """

    tier_name: str
    min_distance_meters: float
    max_distance_meters: Optional[float]
    base_fare_yuan: int
    increment_per_20km_yuan: int


FARE_RULES: Tuple[FareRule, ...] = (
    FareRule("Basic", 0, 6000, 3, 0),
    FareRule("Progressive", 6000, 12000, 4, 0),
    FareRule("Progressive", 12000, 22000, 5, 0),
    FareRule("Progressive", 22000, 32000, 6, 0),
    FareRule("Extended", 32000, None, 7, 1),
)

EXTENDED_STEP_METERS = 20000


def _validate_distance(distance: float) -> int:
    """Validate a distance in meters and return it rounded up to a whole meter."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("Distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("Distance must be a finite number")
    if distance < 0:
        raise ValueError("Distance cannot be negative")
    return math.ceil(distance)


def Sum_money(distance: float) -> int:
    """Calculate the subway fare in yuan for a travelled distance.

    Args:
        distance: Travelled distance in meters.

    Returns:
        The fare in whole yuan.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative, NaN or infinite.
    """
    meters = _validate_distance(distance)
    for rule in FARE_RULES:
        in_lower = meters >= rule.min_distance_meters
        in_upper = rule.max_distance_meters is None or meters < rule.max_distance_meters
        if in_lower and in_upper:
            if rule.increment_per_20km_yuan == 0:
                return rule.base_fare_yuan
            steps = int((meters - rule.min_distance_meters) // EXTENDED_STEP_METERS)
            return rule.base_fare_yuan + steps * rule.increment_per_20km_yuan
    # Unreachable because the last rule is open-ended, kept as a safeguard.
    raise ValueError(f"No fare rule matches distance {distance}")


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate the travel time in minutes.

    Travel time is derived from an average operating speed of 35 km/h, plus a
    fixed allowance of 4 minutes for every transfer.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line changes.

    Returns:
        Estimated travel time in minutes.
    """
    meters = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    travel_minutes = (meters / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    transfer_minutes = transfer_count * TRANSFER_TIME_MINUTES
    return round(travel_minutes + transfer_minutes, 2)


def describe_fare_rules() -> str:
    """Return a human readable description of the fare structure."""
    lines = []
    for rule in FARE_RULES:
        upper = "+" if rule.max_distance_meters is None else f"{rule.max_distance_meters / 1000:g} km"
        text = f"{rule.tier_name}: {rule.min_distance_meters / 1000:g} km - {upper}, base {rule.base_fare_yuan} yuan"
        if rule.increment_per_20km_yuan:
            text += f", +{rule.increment_per_20km_yuan} yuan per 20 km"
        lines.append(text)
    return "\n".join(lines)
