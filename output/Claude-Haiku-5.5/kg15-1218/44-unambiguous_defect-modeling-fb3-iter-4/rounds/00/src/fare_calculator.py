"""Beijing Subway fare calculation and travel-time estimation."""

import math
from dataclasses import dataclass
from typing import Optional

# Distance thresholds (meters) and the fare that applies below each one.
# A distance equal to a threshold enters the next tier.
BASIC_FARE_TABLE = (
    (6000.0, 3),
    (12000.0, 4),
    (22000.0, 5),
    (32000.0, 6),
)
EXTENDED_START_M = 32000.0
EXTENDED_BASE_FARE = 7
EXTENDED_INTERVAL_M = 20000.0   # +1 yuan every 20 km beyond 32 km

AVERAGE_SPEED_KMH = 35.0        # average in-train speed including stops
BOARDING_MINUTES = 2.0          # fixed time to enter the system
TRANSFER_MINUTES = 5.0          # walking and waiting time per transfer


@dataclass(frozen=True)
class FareTier:
    """Description of one fare tier (documentation and reference data)."""

    name: str
    min_distance_m: float
    max_distance_m: Optional[float]   # None means open-ended
    base_fare_yuan: int
    increment_yuan: int
    increment_interval_km: float


FARE_TIERS = (
    FareTier("basic", 0.0, 6000.0, 3, 0, 0.0),
    FareTier("progressive_6_12", 6000.0, 12000.0, 4, 0, 0.0),
    FareTier("progressive_12_22", 12000.0, 22000.0, 5, 0, 0.0),
    FareTier("progressive_22_32", 22000.0, 32000.0, 6, 0, 0.0),
    FareTier("extended", 32000.0, None, 7, 1, 20.0),
)


def _validate_distance(distance) -> float:
    """Validate a distance in meters and return it as float."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    value = float(distance)
    if math.isnan(value) or math.isinf(value):
        raise ValueError("distance must be a finite number")
    if value < 0:
        raise ValueError("distance must be non-negative")
    return value


def Sum_money(distance) -> int:
    """Return the subway fare in yuan for a travelled distance.

    Args:
        distance: Travelled distance in meters. Fractional meters are rounded
            up, so any distance inside a tier is charged at that tier.

    Returns:
        Fare in yuan:
        - 3 yuan below 6 km,
        - 4 yuan for 6-12 km,
        - 5 yuan for 12-22 km,
        - 6 yuan for 22-32 km,
        - 7 yuan at 32 km, plus 1 yuan for every further 20 km.

    Raises:
        TypeError: If distance is not numeric.
        ValueError: If distance is negative, NaN or infinite.
    """
    meters = math.ceil(_validate_distance(distance))
    for upper_bound, fare in BASIC_FARE_TABLE:
        if meters < upper_bound:
            return fare
    extra_steps = int((meters - EXTENDED_START_M) // EXTENDED_INTERVAL_M)
    return EXTENDED_BASE_FARE + extra_steps


def calculate_estimated_time(distance, transfer_count) -> float:
    """Estimate travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers (non-negative integer).

    Returns:
        Estimated time in minutes, rounded to two decimals.

    Raises:
        TypeError / ValueError: On invalid input.
    """
    meters = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    speed_m_per_min = AVERAGE_SPEED_KMH * 1000.0 / 60.0
    minutes = (BOARDING_MINUTES
               + meters / speed_m_per_min
               + transfer_count * TRANSFER_MINUTES)
    return round(minutes, 2)
