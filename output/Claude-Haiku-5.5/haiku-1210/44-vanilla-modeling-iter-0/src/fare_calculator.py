"""Fare calculation based on the Beijing Subway fare structure and time estimation.

Fare tiers (distance is ceiled to whole meters, then left-closed/right-open intervals):
    [0, 6000) m        -> 3 yuan
    [6000, 12000) m    -> 4 yuan
    [12000, 22000) m   -> 5 yuan
    [22000, 32000) m   -> 6 yuan
    >= 32000 m        -> 7 yuan, +1 yuan for every further 20 km
"""
import math
from dataclasses import dataclass
from typing import Tuple


@dataclass(frozen=True)
class FareRule:
    """One fare tier: distances in [min_distance, max_distance) cost `fare` yuan."""

    min_distance: float
    max_distance: float
    fare: int


class FareCalculationError(ValueError):
    """Raised when a distance cannot be converted into a fare."""


FARE_RULES: Tuple[FareRule, ...] = (
    FareRule(0, 6000, 3),
    FareRule(6000, 12000, 4),
    FareRule(12000, 22000, 5),
    FareRule(22000, 32000, 6),
)

EXTENDED_START_DISTANCE = 32000   # meters where the extended tier begins
EXTENDED_STEP_DISTANCE = 20000    # meters per extra yuan in the extended tier
EXTENDED_START_FARE = 7           # fare at the start of the extended tier

MINUTES_PER_KM = 1.5              # average travel time per kilometer
MINUTES_PER_TRANSFER = 5.0        # average time spent per transfer


def _normalize_distance(distance) -> int:
    """Validate a distance in meters and ceil it to whole meters.

    Raises:
        FareCalculationError: If the value is not a finite non-negative number.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise FareCalculationError(f"Distance must be a number, got {distance!r}")
    if math.isnan(distance) or math.isinf(distance):
        raise FareCalculationError("Distance must be a finite number")
    if distance < 0:
        raise FareCalculationError("Distance must not be negative")
    return math.ceil(distance)


def Sum_money(distance: float) -> int:  # noqa: N802 - name fixed by the interface
    """Return the subway fare in yuan for a distance given in meters.

    Fractional distances are rounded up (ceiling) before tier lookup, and boundary
    values belong to the higher tier (e.g. 6000 m costs 4 yuan).

    Args:
        distance: Travel distance in meters.

    Returns:
        Fare in yuan (integer).

    Raises:
        FareCalculationError: If the distance is invalid.
    """
    meters = _normalize_distance(distance)
    for rule in FARE_RULES:
        if rule.min_distance <= meters < rule.max_distance:
            return rule.fare
    steps = (meters - EXTENDED_START_DISTANCE) // EXTENDED_STEP_DISTANCE
    return EXTENDED_START_FARE + int(steps)


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate travel time in minutes from distance (meters) and transfer count.

    Uses about 1.5 minutes per kilometer plus about 5 minutes per transfer.

    Raises:
        ValueError: If the distance or transfer count is invalid.
    """
    if distance < 0:
        raise ValueError("Distance must not be negative")
    if transfer_count < 0:
        raise ValueError("Transfer count must not be negative")
    return (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
