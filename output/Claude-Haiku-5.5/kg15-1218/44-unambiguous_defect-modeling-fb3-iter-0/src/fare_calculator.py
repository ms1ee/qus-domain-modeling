"""
Fare calculation based on the Beijing Subway fare structure.

Fare tiers (distance in meters, fractional distances rounded up):
  0 - 6 km      : 3 yuan
  6 - 12 km     : 4 yuan
  12 - 22 km    : 5 yuan
  22 - 32 km    : 6 yuan
  over 32 km    : 7 yuan, plus 1 yuan for every further 20 km
"""

import math
from dataclasses import dataclass

AVERAGE_SPEED_KMH = 35.0
TRANSFER_MINUTES = 5.0


@dataclass(frozen=True)
class FareRule:
    """One fare tier of the fare structure."""
    tier_name: str
    min_distance_meters: float
    max_distance_meters: float
    base_fare_yuan: int
    increment_per_step_yuan: int
    step_distance_meters: float


FARE_RULES = (
    FareRule("Basic", 0.0, 6000.0, 3, 0, 0.0),
    FareRule("Progressive 6-12 km", 6000.0, 12000.0, 4, 0, 0.0),
    FareRule("Progressive 12-22 km", 12000.0, 22000.0, 5, 0, 0.0),
    FareRule("Progressive 22-32 km", 22000.0, 32000.0, 6, 0, 0.0),
    FareRule("Extended over 32 km", 32000.0, math.inf, 7, 1, 20000.0),
)


@dataclass(frozen=True)
class Fare:
    """Result of a fare calculation."""
    amount_yuan: int
    calculated_distance_meters: float


def _normalize_distance(distance):
    """Convert a distance to a non-negative finite float or raise ValueError."""
    try:
        value = float(distance)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Distance must be a number, got {distance!r}") from exc
    if math.isnan(value) or math.isinf(value):
        raise ValueError("Distance must be a finite number")
    if value < 0:
        raise ValueError("Distance cannot be negative")
    return value


def find_fare_rule(distance_meters):
    """Return the FareRule whose tier contains ``distance_meters``."""
    for rule in FARE_RULES:
        if rule.min_distance_meters <= distance_meters < rule.max_distance_meters:
            return rule
    raise ValueError(f"No fare rule covers distance {distance_meters}")


def Sum_money(distance) -> int:
    """
    Compute the fare in yuan for a trip of ``distance`` meters.

    Fractional meters are rounded up, so 5999.5 m is charged as 6000 m.
    Boundary values follow the tier starting at that value:
    6000 m -> 4 yuan, 12000 m -> 5 yuan, 22000 m -> 6 yuan, 32000 m -> 7 yuan.

    Raises:
        ValueError: If the distance is not a valid non-negative number.
    """
    value = math.ceil(_normalize_distance(distance))
    rule = find_fare_rule(value)
    if rule.step_distance_meters <= 0:
        return rule.base_fare_yuan
    steps = int((value - rule.min_distance_meters) // rule.step_distance_meters)
    return rule.base_fare_yuan + steps * rule.increment_per_step_yuan


def calculate_fare(distance) -> Fare:
    """Return a Fare object for ``distance`` meters."""
    value = math.ceil(_normalize_distance(distance))
    return Fare(amount_yuan=Sum_money(value), calculated_distance_meters=float(value))


def _normalize_transfer_count(transfer_count):
    """Accept non-negative integers or integral floats; raise ValueError otherwise."""
    if isinstance(transfer_count, bool):
        raise ValueError("transfer_count must be a non-negative integer")
    try:
        value = float(transfer_count)
    except (TypeError, ValueError) as exc:
        raise ValueError("transfer_count must be a non-negative integer") from exc
    if math.isnan(value) or math.isinf(value) or value < 0 or value != int(value):
        raise ValueError("transfer_count must be a non-negative integer")
    return int(value)


def calculate_estimated_time(distance, transfer_count) -> float:
    """
    Estimate travel time in minutes.

    Uses an average operating speed of 35 km/h for the riding time, plus a
    fixed walking allowance for every transfer.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of line changes.

    Returns:
        float: Estimated travel time in minutes.
    """
    meters = _normalize_distance(distance)
    transfers = _normalize_transfer_count(transfer_count)
    riding_minutes = (meters / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return float(riding_minutes + transfers * TRANSFER_MINUTES)
