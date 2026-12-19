"""Beijing Subway fare calculation and travel time estimation."""

import math
from dataclasses import dataclass
from typing import List

METERS_PER_KM = 1000.0
EXTENSION_STEP_KM = 20
EXTENSION_FARE_INCREMENT = 1
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MINUTES = 5.0


@dataclass(frozen=True)
class FareTier:
    """A distance band and its fare in yuan.

    The band covers distances greater than ``min_distance_km`` and up to and
    including ``max_distance_km``.
    """

    min_distance_km: float
    max_distance_km: float
    fare: int


# Basic fare structure (0-6 km is the first band, 3 yuan).
FARE_TIERS: List[FareTier] = [
    FareTier(0.0, 6.0, 3),
    FareTier(6.0, 12.0, 4),
    FareTier(12.0, 22.0, 5),
    FareTier(22.0, 32.0, 6),
]


def round_up_km(distance_m: float) -> int:
    """Convert meters to kilometers rounded up to a whole kilometer.

    Any fractional part of a kilometer is treated as a full kilometer for
    fare purposes. A tiny epsilon is removed first to avoid floating point
    artifacts such as 12000.0000001 m becoming 13 km.
    """
    if distance_m < 0:
        raise ValueError("distance must be non-negative")
    return math.ceil(round(distance_m / METERS_PER_KM, 9))


def Sum_money(distance) -> int:
    """Return the subway fare in yuan for a travel distance given in meters.

    Fare structure:
        0-6 km: 3 yuan; 6-12 km: 4 yuan; 12-22 km: 5 yuan; 22-32 km: 6 yuan.
        Beyond 32 km: 1 yuan more for every additional 20 km (or part thereof).

    Raises:
        TypeError: if distance is not a number.
        ValueError: if distance is negative or not finite.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must be non-negative")

    km = round_up_km(distance)
    for tier in FARE_TIERS:
        if km <= tier.max_distance_km:
            return tier.fare

    last = FARE_TIERS[-1]
    extra_km = km - last.max_distance_km
    steps = math.ceil(extra_km / EXTENSION_STEP_KM)
    return last.fare + steps * EXTENSION_FARE_INCREMENT


def calculate_estimated_time(distance, transfer_count) -> float:
    """Estimate the travel time in minutes for a distance in meters.

    The estimate combines riding time at an average speed with a fixed
    allowance for each transfer.

    Raises:
        ValueError: if distance or transfer_count is negative.
    """
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    riding_minutes = (distance / METERS_PER_KM) / AVERAGE_SPEED_KMH * 60.0
    return riding_minutes + transfer_count * TRANSFER_TIME_MINUTES
