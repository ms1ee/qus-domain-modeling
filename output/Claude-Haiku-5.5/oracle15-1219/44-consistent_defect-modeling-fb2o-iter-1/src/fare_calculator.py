"""Fare calculation and travel-time estimation for the Beijing Subway."""

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class FareRule:
    """A fare tier.

    Tiers use left-closed, right-open intervals: a distance equal to a lower
    bound enters the next tier.

    Attributes:
        min_distance_m: Lower bound of the tier in meters (inclusive).
        max_distance_m: Upper bound of the tier in meters (exclusive), None if open.
        base_fare_yuan: Fare charged at the start of the tier.
        increment_per_km_yuan: Extra yuan per 20 km beyond 32 km (extended tier only).
    """

    min_distance_m: float
    max_distance_m: object
    base_fare_yuan: int
    increment_per_km_yuan: float


# Fare tiers, expressed with left-closed, right-open intervals.
FARE_RULES = (
    FareRule(0, 6000, 3, 0.0),
    FareRule(6000, 12000, 4, 0.0),
    FareRule(12000, 22000, 5, 0.0),
    FareRule(22000, 32000, 6, 0.0),
    FareRule(32000, None, 7, 1.0),  # extended tier: +1 yuan per 20 km after 32 km
)

EXTENDED_STEP_M = 20000
EXTENDED_START_M = 32000


def _normalize_distance(distance):
    """Validate the distance and round fractional meters up."""
    try:
        value = float(distance)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid distance: {distance!r}") from exc
    if math.isnan(value) or value < 0:
        raise ValueError(f"Distance must be a non-negative number, got {distance!r}")
    return math.ceil(value)


def Sum_money(distance):
    """Calculate the subway fare for a travelled distance.

    Args:
        distance: Travelled distance in meters. Fractional meters are rounded up.

    Returns:
        int: Fare in yuan.
    """
    d = _normalize_distance(distance)
    if d < 6000:
        return 3
    if d < 12000:
        return 4
    if d < 22000:
        return 5
    if d < EXTENDED_START_M:
        return 6
    # Extended tier: 32000-51999 m -> 7 yuan, 52000-71999 m -> 8 yuan, ...
    extra_steps = (d - EXTENDED_START_M) // EXTENDED_STEP_M
    return 7 + int(extra_steps)


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Uses about 1.5 minutes per kilometre plus about 5 minutes per transfer.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers.

    Returns:
        float: Estimated time in minutes.
    """
    km = float(distance) / 1000.0
    return km * 1.5 + int(transfer_count) * 5.0
