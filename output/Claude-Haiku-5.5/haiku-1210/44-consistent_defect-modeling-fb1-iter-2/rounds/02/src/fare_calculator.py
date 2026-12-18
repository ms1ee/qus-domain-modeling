"""Fare calculation and travel-time estimation for the Beijing Subway."""

from __future__ import annotations

import math

# Average travel-time model used for estimates.
MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0

# Fare thresholds in meters, matching the PRD boundary examples:
#   6000 m -> 3 yuan, 12000 m -> 4 yuan, 22000 m -> 6 yuan, 32000 m -> 6 yuan.
BASIC_UPPER_METERS = 6000.0        # up to and including 6 km: 3 yuan
PROGRESSIVE_12_METERS = 12000.0    # up to and including 12 km: 4 yuan
PROGRESSIVE_22_METERS = 22000.0    # below 22 km: 5 yuan; 22 km and above: 6 yuan
PROGRESSIVE_32_METERS = 32000.0    # up to and including 32 km: 6 yuan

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

    Fractional distances are rounded up to the next whole meter.

    Examples:
        Sum_money(5000) == 3, Sum_money(6000) == 3, Sum_money(12000) == 4,
        Sum_money(22000) == 6, Sum_money(32000) == 6, Sum_money(40000) == 7,
        Sum_money(52001) == 8.
    """
    meters = math.ceil(_validate_distance(distance))
    if meters <= BASIC_UPPER_METERS:
        return 3
    if meters <= PROGRESSIVE_12_METERS:
        return 4
    if meters < PROGRESSIVE_22_METERS:
        return 5
    if meters <= PROGRESSIVE_32_METERS:
        return 6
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
