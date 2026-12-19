"""Fare and travel-time calculation for the Beijing Subway.

Fare structure (distance in meters):
  0 - 6 km      : 3 yuan
  6 - 12 km     : 4 yuan
  12 - 22 km    : 5 yuan
  22 - 32 km    : 6 yuan
  over 32 km    : 7 yuan, +1 yuan for every further 20 km

Boundary values belong to the higher tier (6000 m -> 4 yuan, 32000 m -> 7 yuan).
Fractional distances are floored to the tier of the whole-meter position.
"""

import math
from dataclasses import dataclass
from typing import Optional

AVERAGE_SPEED_KMH = 35.0
BOARDING_MINUTES = 2.0
MINUTES_PER_TRANSFER = 5.0


@dataclass(frozen=True)
class FareRule:
    """One distance tier of the fare table."""

    min_distance_meters: float
    max_distance_meters: Optional[float]
    fare_yuan: int
    extension_step_kilometers: int = 0


FARE_RULES = (
    FareRule(0.0, 6000.0, 3),
    FareRule(6000.0, 12000.0, 4),
    FareRule(12000.0, 22000.0, 5),
    FareRule(22000.0, 32000.0, 6),
    FareRule(32000.0, None, 7, extension_step_kilometers=20),
)


def Sum_money(distance):
    """Return the fare in yuan (int) for a travelled distance in meters.

    Raises ValueError for negative or non-numeric distances.
    """
    if isinstance(distance, bool):
        raise ValueError("distance must be a number of meters")
    try:
        value = float(distance)
    except (TypeError, ValueError) as exc:
        raise ValueError("distance must be a number of meters") from exc
    if math.isnan(value) or math.isinf(value):
        raise ValueError("distance must be a finite number")
    if value < 0:
        raise ValueError("distance must be non-negative")

    for rule in FARE_RULES:
        if rule.max_distance_meters is None or value < rule.max_distance_meters:
            if rule.extension_step_kilometers:
                step_meters = rule.extension_step_kilometers * 1000
                steps = int((value - rule.min_distance_meters) // step_meters)
                return rule.fare_yuan + steps
            return rule.fare_yuan
    # Unreachable because the last rule has no upper bound.
    raise ValueError("no fare rule matches the distance")


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Uses an average operating speed of 35 km/h, a fixed boarding allowance and
    a penalty of MINUTES_PER_TRANSFER minutes per transfer.
    """
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    travel_minutes = (float(distance) / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = travel_minutes + transfer_count * MINUTES_PER_TRANSFER
    if distance > 0:
        total += BOARDING_MINUTES
    return round(total, 2)
