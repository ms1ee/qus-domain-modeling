"""Beijing Subway fare calculation and travel time estimation."""

import math
from dataclasses import dataclass
from typing import Tuple


@dataclass(frozen=True)
class FareTier:
    """A distance band in kilometers (lower bound inclusive, upper bound exclusive) and its fare."""
    min_distance_km: float
    max_distance_km: float
    fare_amount: int


# Basic fare structure: 0-6 km 3 yuan, 6-12 km 4 yuan, 12-22 km 5 yuan, 22-32 km 6 yuan.
FARE_TIERS: Tuple[FareTier, ...] = (
    FareTier(0.0, 6.0, 3),
    FareTier(6.0, 12.0, 4),
    FareTier(12.0, 22.0, 5),
    FareTier(22.0, 32.0, 6),
)
# Extended fare: from 32 km on, +1 yuan for every 20 km (or part thereof).
EXTENDED_START_KM = 32.0
EXTENDED_INTERVAL_KM = 20.0
EXTENDED_INCREMENT = 1

# Average operating speed used for time estimation, and average time lost per transfer.
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MINUTES = 5.0


def Sum_money(distance: float) -> int:
    """Return the subway fare in yuan for a travel distance given in meters.

    The distance is rounded up to whole kilometers (ceiling rounding), and the rounded
    kilometer count selects the band: a band starts at its lower bound
    (e.g. 6 km -> 4 yuan, 12 km -> 5 yuan, 22 km -> 6 yuan). From 32 km on, the fare is
    6 yuan plus 1 yuan for every 20 km (or part thereof) beyond 32 km.

    Raises:
        TypeError: If the distance is not a number.
        ValueError: If the distance is negative or not finite.
    """
    if not isinstance(distance, (int, float)) or isinstance(distance, bool):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be finite")
    if distance < 0:
        raise ValueError(f"distance must be non-negative, got {distance}")

    # Ceiling rounding of the fractional kilometers (small epsilon guards float noise).
    km_rounded = math.ceil(distance / 1000.0 - 1e-9)
    if km_rounded < 0:
        km_rounded = 0

    for tier in FARE_TIERS:
        if tier.min_distance_km <= km_rounded < tier.max_distance_km:
            return tier.fare_amount

    # Extended tiers from 32 km on.
    base_fare = FARE_TIERS[-1].fare_amount
    extra_km = km_rounded - EXTENDED_START_KM
    steps = math.ceil(extra_km / EXTENDED_INTERVAL_KM)
    return int(base_fare + steps * EXTENDED_INCREMENT)


class FareCalculator:
    """Object wrapper around the fare rules, exposing the configured parameters."""

    def __init__(self) -> None:
        self.tiers: Tuple[FareTier, ...] = FARE_TIERS
        self.extended_interval_km = EXTENDED_INTERVAL_KM
        self.extended_increment = EXTENDED_INCREMENT
        self.ceiling_rounding = True

    def calculate(self, distance: float) -> int:
        """Return the fare in yuan for the distance in meters."""
        return Sum_money(distance)


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate travel time in minutes from distance (meters) and transfer count.

    Time = riding time at the average speed + a fixed allowance per transfer.

    Raises:
        ValueError: If distance or transfer_count is negative.
    """
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    riding_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return riding_minutes + transfer_count * TRANSFER_TIME_MINUTES
