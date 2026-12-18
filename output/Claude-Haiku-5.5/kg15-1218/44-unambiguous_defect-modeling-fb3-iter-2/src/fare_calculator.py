"""Beijing Subway fare calculation and travel-time estimation."""

import math
from dataclasses import dataclass


class FareCalculationError(ValueError):
    """Raised when a fare cannot be calculated from the given distance."""


@dataclass(frozen=True)
class FareTier:
    """A distance band (meters, lower bound inclusive, upper bound exclusive) and its fare in yuan."""

    name: str
    min_distance: float
    max_distance: float
    fare: int


# Basic and progressive tiers of the Beijing Subway fare structure.
FARE_TIERS = (
    FareTier("basic", 0, 6000, 3),
    FareTier("progressive-1", 6000, 12000, 4),
    FareTier("progressive-2", 12000, 22000, 5),
    FareTier("progressive-3", 22000, 32000, 6),
)

# Extended tier: from 32 km onwards, +1 yuan for every further 20 km.
EXTENDED_TIER_START_METERS = 32000
EXTENDED_BASE_FARE = 7
EXTENDED_STEP_METERS = 20000

# Travel-time model parameters.
AVERAGE_SPEED_M_PER_MIN = 35000 / 60  # about 35 km/h average operating speed
BOARDING_MINUTES = 2.0
MINUTES_PER_TRANSFER = 5.0


def Sum_money(distance) -> int:
    """Return the subway fare in yuan for a travelled distance in meters.

    Fractional meters are rounded up. Tier boundaries belong to the higher tier:
    6000 m -> 4 yuan, 12000 m -> 5 yuan, 22000 m -> 6 yuan, 32000 m -> 7 yuan.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise FareCalculationError(f"Distance must be a number, got {type(distance).__name__}")
    if not math.isfinite(distance):
        raise FareCalculationError("Distance must be a finite number")
    if distance < 0:
        raise FareCalculationError("Distance must be non-negative")

    meters = math.ceil(distance)
    for tier in FARE_TIERS:
        if tier.min_distance <= meters < tier.max_distance:
            return tier.fare

    extra = meters - EXTENDED_TIER_START_METERS
    return EXTENDED_BASE_FARE + int(extra // EXTENDED_STEP_METERS)


def calculate_estimated_time(distance, transfer_count) -> float:
    """Estimate the travel time in minutes from distance (meters) and transfer count.

    The estimate is boarding time plus in-train time at an average speed,
    plus a fixed transfer time for every line change.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance < 0:
        raise FareCalculationError("Distance must be a non-negative number")
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise FareCalculationError("Transfer count must be a non-negative integer")
    travel = distance / AVERAGE_SPEED_M_PER_MIN
    total = BOARDING_MINUTES + travel + transfer_count * MINUTES_PER_TRANSFER
    return round(total, 1)
