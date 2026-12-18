"""Beijing Subway fare calculation and travel-time estimation."""

from __future__ import annotations

import math

# (upper limit in kilometers, fare in yuan) for the progressive tiers.
# 0-6 km: 3 yuan, 6-12 km: 4 yuan, 12-22 km: 5 yuan, 22-32 km: 6 yuan.
BASE_FARE_TIERS: tuple[tuple[int, int], ...] = (
    (6, 3),
    (12, 4),
    (22, 5),
    (32, 6),
)
# Beyond 32 km, each extra 20 km (or part thereof) adds 1 yuan.
EXTENSION_THRESHOLD_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_STEP_FARE = 1

AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MIN = 3.0


class FareCalculationError(ValueError):
    """Raised when fare or time calculation receives invalid input."""


def _validate_distance(distance: float) -> float:
    """Validate a distance in meters and return it as float."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise FareCalculationError("distance must be a number of meters")
    value = float(distance)
    if math.isnan(value) or math.isinf(value):
        raise FareCalculationError("distance must be a finite number")
    if value < 0:
        raise FareCalculationError("distance must not be negative")
    return value


def Sum_money(distance: float) -> int:
    """Return the fare in yuan for a trip of ``distance`` meters.

    The distance is rounded up to whole kilometers (ceiling rounding), then
    mapped onto the progressive fare tiers. Distances beyond 32 km add one yuan
    for every started 20 km.

    Raises:
        FareCalculationError: If the distance is not a valid non-negative number.
    """
    meters = _validate_distance(distance)
    kilometers = math.ceil(meters / 1000.0)

    for limit_km, fare in BASE_FARE_TIERS:
        if kilometers <= limit_km:
            return fare

    extra_km = kilometers - EXTENSION_THRESHOLD_KM
    base_fare = BASE_FARE_TIERS[-1][1]
    extra_steps = math.ceil(extra_km / EXTENSION_STEP_KM)
    return base_fare + extra_steps * EXTENSION_STEP_FARE


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate the travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line transfers on the route.

    Returns:
        Estimated time in minutes, rounded to two decimals.

    Raises:
        FareCalculationError: If the inputs are invalid.
    """
    meters = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise FareCalculationError("transfer_count must be a non-negative integer")
    travel_minutes = (meters / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    transfer_minutes = transfer_count * TRANSFER_TIME_MIN
    return round(travel_minutes + transfer_minutes, 2)
