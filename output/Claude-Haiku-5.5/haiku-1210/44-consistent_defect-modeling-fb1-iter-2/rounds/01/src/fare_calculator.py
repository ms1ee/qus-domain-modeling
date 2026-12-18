"""Fare calculation and travel-time estimation for the Beijing Subway."""

from __future__ import annotations

import math

# Average travel-time model used for estimates.
MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0

# Basic and progressive tiers, expressed in meters as [low, high) intervals.
# A distance equal to a boundary is charged at the next higher tier.
FARE_TIERS = (
    (0.0, 6000.0, 3),
    (6000.0, 12000.0, 4),
    (12000.0, 22000.0, 5),
    (22000.0, 32000.0, 6),
)

# Extended tier: beyond 32 km, one extra yuan for every further 20 km
# (32-52 km: 7 yuan, 52-72 km: 8 yuan, ...).
EXTENDED_START_METERS = 32000.0
EXTENDED_STEP_METERS = 20000.0
EXTENDED_BASE_FARE = 6


def _validate_distance(distance: float) -> float:
    """Ensure distance is a finite, non-negative real number."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError(f"distance must be a number, got {type(distance).__name__}")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must be non-negative")
    return distance


def Sum_money(distance: float) -> int:
    """Return the subway fare in yuan for a travelled distance in meters.

    Fractional distances are rounded up to the next whole meter, then the
    left-closed, right-open tier rule is applied.

    Examples:
        Sum_money(5999) == 3, Sum_money(6000) == 4, Sum_money(22000) == 6,
        Sum_money(32000) == 6, Sum_money(32001) == 7, Sum_money(52000) == 7.
    """
    meters = math.ceil(_validate_distance(distance))
    for low, high, fare in FARE_TIERS:
        if low <= meters < high:
            return fare
    extra_steps = math.ceil((meters - EXTENDED_START_METERS) / EXTENDED_STEP_METERS)
    return EXTENDED_BASE_FARE + extra_steps


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate the travel time in minutes.

    Args:
        distance: travelled distance in meters.
        transfer_count: number of line changes.

    Returns:
        About 1.5 minutes per kilometer plus about 5 minutes per transfer.
    """
    meters = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    return (meters / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
