"""Fare and travel-time calculations for the Beijing Subway.

Fare structure (distance rounded up to whole kilometers):
    0-6 km    -> 3 yuan
    6-12 km   -> 4 yuan
    12-22 km  -> 5 yuan
    22-32 km  -> 6 yuan
    > 32 km   -> 6 yuan + 1 yuan for every further (or partial) 20 km
"""

import math
import numbers
from dataclasses import dataclass


@dataclass(frozen=True)
class FareRule:
    """A distance tier and its fare (upper bound inclusive)."""

    min_distance_km: float
    max_distance_km: float
    fare: int


# Tiers for distances up to 32 km.
FARE_RULES: tuple = (
    FareRule(0, 6, 3),
    FareRule(6, 12, 4),
    FareRule(12, 22, 5),
    FareRule(22, 32, 6),
)

BASE_MAX_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_STEP_FARE = 1
METERS_PER_KM = 1000
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MINUTES = 5.0


def _validate_distance(distance) -> None:
    """Ensure a distance in meters is a finite, non-negative real number."""
    if isinstance(distance, bool) or not isinstance(distance, numbers.Real):
        raise TypeError(f"Distance must be a number, got {type(distance).__name__}")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("Distance must be a finite number")
    if distance < 0:
        raise ValueError("Distance must be non-negative")


def billable_km(distance: float) -> int:
    """Convert meters to billable kilometers, rounding fractional km upward."""
    _validate_distance(distance)
    return math.ceil(distance / METERS_PER_KM)


def Sum_money(distance: float) -> int:
    """Return the subway fare (in yuan) for a distance given in meters."""
    km = billable_km(distance)
    for rule in FARE_RULES:
        if km <= rule.max_distance_km:
            return rule.fare
    # Beyond 32 km: +1 yuan for every started 20 km.
    extra_km = km - BASE_MAX_KM
    steps = -(-extra_km // EXTENSION_STEP_KM)
    return FARE_RULES[-1].fare + steps * EXTENSION_STEP_FARE


class FareCalculator:
    """Object-oriented wrapper around the fare structure."""

    def __init__(self, rules: tuple = FARE_RULES) -> None:
        self.rules = rules

    def calculate(self, distance: float) -> int:
        """Return the fare for a distance in meters."""
        return Sum_money(distance)


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate travel time in minutes for a distance in meters.

    Uses an average operating speed plus a fixed allowance per transfer.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    riding_minutes = (distance / METERS_PER_KM) / AVERAGE_SPEED_KMH * 60.0
    return float(riding_minutes + transfer_count * TRANSFER_TIME_MINUTES)
