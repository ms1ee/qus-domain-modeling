"""Fare and travel time calculation for the Beijing Subway.

Fare structure (distance in meters, tiers are half-open ranges as in the PRD):
    [0, 6 km)     : 3 yuan
    [6, 12 km)    : 4 yuan
    [12, 22 km)   : 5 yuan
    [22, 32 km)   : 6 yuan
    >= 32 km      : 7 yuan, plus 1 yuan for every further started 20 km
                    (32-52 km: 7, 52-72 km: 8, ...)

Fractional meters are rounded up (ceiling) before the tier lookup.
"""
from __future__ import annotations

import math

# (exclusive upper bound in meters, fare in yuan) for the progressive tiers.
FARE_TIERS: list[tuple[int, int]] = [(6000, 3), (12000, 4), (22000, 5), (32000, 6)]
EXTENSION_START_M = 32000
EXTENSION_BASE_FARE_YUAN = 7
EXTENSION_STEP_M = 20000
EXTENSION_FARE_YUAN = 1

# Parameters for the estimated travel time.
AVERAGE_SPEED_KMH = 35.0
TRANSFER_WAIT_MINUTES = 5.0


def Sum_money(distance: int) -> int:
    """Calculate the fare (in yuan) for a trip of ``distance`` meters.

    Args:
        distance: Trip distance in meters. Fractional values are rounded up.

    Returns:
        Fare in yuan as an integer.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative or not finite.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if not math.isfinite(distance):
        raise ValueError("distance must be finite")
    if distance < 0:
        raise ValueError("distance must be non-negative")

    meters = math.ceil(distance)
    for upper_m, fare in FARE_TIERS:
        if meters < upper_m:
            return fare

    extra_steps = (meters - EXTENSION_START_M) // EXTENSION_STEP_M
    return EXTENSION_BASE_FARE_YUAN + extra_steps * EXTENSION_FARE_YUAN


def calculate_estimated_time(distance: int, transfer_count: int) -> float:
    """Estimate the travel time in minutes.

    Args:
        distance: Trip distance in meters.
        transfer_count: Number of transfers on the trip.

    Returns:
        Estimated travel time in minutes, rounded to two decimals.

    Raises:
        TypeError: If arguments are not numbers.
        ValueError: If arguments are negative.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if distance < 0 or transfer_count < 0:
        raise ValueError("distance and transfer_count must be non-negative")

    riding_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = riding_minutes + transfer_count * TRANSFER_WAIT_MINUTES
    return round(total, 2)
