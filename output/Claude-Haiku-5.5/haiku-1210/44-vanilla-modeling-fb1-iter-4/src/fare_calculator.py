"""Fare calculation based on the Beijing Subway fare structure, plus the
estimated travel time model used in route summaries."""
import math
from dataclasses import dataclass


@dataclass(frozen=True)
class FareRule:
    """A distance tier and its fare. Intervals are left-closed, right-open."""

    tier_name: str
    min_distance_meters: float
    max_distance_meters: float
    fare: int


# Basic and progressive tiers (distances in meters, [min, max)).
FARE_RULES = (
    FareRule("basic", 0, 6000, 3),
    FareRule("progressive-1", 6000, 12000, 4),
    FareRule("progressive-2", 12000, 22000, 5),
    FareRule("progressive-3", 22000, 32000, 6),
)

# Extended tier: over 32 km, +1 yuan for every additional 20 km.
EXTENDED_TIER_START_METERS = 32000
EXTENDED_TIER_STEP_METERS = 20000
EXTENDED_TIER_BASE_FARE = 7

# Travel time model.
MINUTES_PER_KILOMETER = 1.5
MINUTES_PER_TRANSFER = 5.0


def get_fare_rules() -> tuple:
    """Return the configured basic/progressive fare rules."""
    return FARE_RULES


def _validate_number(value, name: str) -> float:
    """Ensure ``value`` is a finite, non-negative real number."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be a number, got {type(value).__name__}")
    if math.isnan(value) or math.isinf(value):
        raise ValueError(f"{name} must be a finite number")
    if value < 0:
        raise ValueError(f"{name} must be non-negative")
    return value


def Sum_money(distance: float) -> int:
    """Return the fare in yuan for a travel distance given in meters.

    Fractional distances are rounded up (ceiling) before tier lookup, and tier
    intervals are left-closed and right-open, so exactly 6000 m costs 4 yuan,
    12000 m costs 5 yuan, 22000 m costs 6 yuan and 32000 m costs 7 yuan.
    """
    _validate_number(distance, "distance")
    meters = math.ceil(distance)
    for rule in FARE_RULES:
        if rule.min_distance_meters <= meters < rule.max_distance_meters:
            return rule.fare
    extra_steps = (meters - EXTENDED_TIER_START_METERS) // EXTENDED_TIER_STEP_METERS
    return EXTENDED_TIER_BASE_FARE + int(extra_steps)


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate travel time in minutes from distance (meters) and transfer count.

    Uses about 1.5 minutes per kilometer plus about 5 minutes per transfer.
    """
    _validate_number(distance, "distance")
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    return (distance / 1000.0) * MINUTES_PER_KILOMETER + transfer_count * MINUTES_PER_TRANSFER
