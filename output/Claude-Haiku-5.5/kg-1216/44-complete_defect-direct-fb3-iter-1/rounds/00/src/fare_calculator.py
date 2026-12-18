"""Beijing Subway fare calculation and travel time estimation."""
from __future__ import annotations

import math

# (upper bound in km inclusive, fare in yuan) for the progressive tiers.
# 0-6 km: 3 yuan, 6-12 km: 4 yuan, 12-22 km: 5 yuan, 22-32 km: 6 yuan.
BASE_FARE_TIERS = ((6, 3), (12, 4), (22, 5), (32, 6))
EXTENSION_THRESHOLD_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_STEP_FARE = 1

AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MINUTES = 5.0


def _validate_distance(distance) -> None:
    """Ensure distance is a finite, non-negative number (meters)."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must be non-negative")


def distance_to_ceiling_km(distance: float) -> int:
    """Convert meters to kilometers, rounding fractional kilometers up."""
    _validate_distance(distance)
    return math.ceil(distance / 1000)


def Sum_money(distance: float) -> int:
    """Return the subway fare in yuan for a trip of ``distance`` meters.

    Fractional kilometers are rounded up before the fare tier is looked up.
    Beyond 32 km, 1 yuan is added for every 20 km (or fraction thereof).
    """
    km = distance_to_ceiling_km(distance)
    for limit_km, fare in BASE_FARE_TIERS:
        if km <= limit_km:
            return fare
    base_fare = BASE_FARE_TIERS[-1][1]
    extra_km = km - EXTENSION_THRESHOLD_KM
    extra_steps = math.ceil(extra_km / EXTENSION_STEP_KM)
    return base_fare + extra_steps * EXTENSION_STEP_FARE


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate travel time in minutes for ``distance`` meters and ``transfer_count`` transfers."""
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    riding_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    transfer_minutes = transfer_count * TRANSFER_TIME_MINUTES
    return round(riding_minutes + transfer_minutes, 2)
