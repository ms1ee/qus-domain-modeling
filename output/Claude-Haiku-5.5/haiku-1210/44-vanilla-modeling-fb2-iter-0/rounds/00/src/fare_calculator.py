"""Fare and travel-time calculation for the Beijing Subway."""

import math
from dataclasses import dataclass
from typing import Tuple

METERS_PER_KM = 1000.0
EXTENDED_START_METERS = 32000
EXTENDED_STEP_METERS = 20000
EXTENDED_STEP_FARE = 1
MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


@dataclass(frozen=True)
class FareTier:
    """A fare band.

    Attributes:
        min_distance_km: Inclusive lower bound of the band in kilometers.
        max_distance_km: Exclusive upper bound in kilometers (inf for the extended tier).
        fare: Fare in yuan for the band.
        increment_km: For the extended tier, kilometers per additional yuan (0 otherwise).
    """

    min_distance_km: float
    max_distance_km: float
    fare: int
    increment_km: float = 0.0


FARE_TIERS: Tuple[FareTier, ...] = (
    FareTier(0.0, 6.0, 3),
    FareTier(6.0, 12.0, 4),
    FareTier(12.0, 22.0, 5),
    FareTier(22.0, 32.0, 6),
    FareTier(32.0, float("inf"), 7, 20.0),
)


def _validate_distance(distance: float) -> float:
    """Validate a distance in meters and return it as float."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError(f"distance must be a number of meters, got {type(distance).__name__}")
    value = float(distance)
    if math.isnan(value) or math.isinf(value):
        raise ValueError("distance must be a finite number")
    if value < 0:
        raise ValueError("distance cannot be negative")
    return value


def Sum_money(distance: float) -> int:
    """Return the fare in yuan for a travelled distance given in meters.

    Fractional meters are rounded up (ceiling). Band boundaries are left-closed,
    right-open: 6000 m costs 4 yuan, 12000 m costs 5 yuan, 22000 m costs 6 yuan,
    and 32000 m costs 7 yuan. Beyond 32 km the fare rises by 1 yuan every 20 km.

    Args:
        distance: Travelled distance in meters.

    Returns:
        Fare in yuan.
    """
    meters = math.ceil(_validate_distance(distance))
    if meters >= EXTENDED_START_METERS:
        steps = (meters - EXTENDED_START_METERS) // EXTENDED_STEP_METERS
        return FARE_TIERS[-1].fare + int(steps) * EXTENDED_STEP_FARE
    for tier in FARE_TIERS[:-1]:
        if meters < tier.max_distance_km * METERS_PER_KM:
            return tier.fare
    return FARE_TIERS[-1].fare  # pragma: no cover - unreachable, kept for safety


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate travel time in minutes.

    Uses about 1.5 minutes per kilometer plus about 5 minutes per transfer.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers.

    Returns:
        Estimated time in minutes.
    """
    meters = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    return (meters / METERS_PER_KM) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER


class FareCalculator:
    """Object wrapper around the fare rules."""

    def __init__(self, rounding_mode: str = "ceil") -> None:
        if rounding_mode != "ceil":
            raise ValueError("only 'ceil' rounding is supported")
        self.rounding_mode = rounding_mode
        self.tiers = FARE_TIERS

    def calculate(self, distance_meters: float) -> int:
        """Return the fare in yuan for the given distance in meters."""
        return Sum_money(distance_meters)
