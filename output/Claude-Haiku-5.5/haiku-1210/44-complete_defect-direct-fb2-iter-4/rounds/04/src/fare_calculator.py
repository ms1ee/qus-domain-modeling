"""Fare and travel time calculation for the Beijing Subway.

Fare structure (distance in whole kilometres, computed by flooring the
distance in meters; each tier's lower bound is inclusive):
    0 km  <= d < 6 km    : 3 yuan
    6 km  <= d < 12 km   : 4 yuan
    12 km <= d < 22 km   : 5 yuan
    22 km <= d <= 32 km  : 6 yuan
    d > 32 km            : 6 yuan + 1 yuan for every further (or partial) 20 km,
                           counted from 32 km on the ceiling-rounded kilometre value
"""

from __future__ import annotations

import math

__all__ = ["Sum_money", "calculate_estimated_time"]

# (lower bound in whole km inclusive, fare in yuan) for the base tiers.
BASE_TIERS_KM = ((0, 3), (6, 4), (12, 5), (22, 6))
BASE_MAX_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_STEP_YUAN = 1

AVERAGE_SPEED_KMH = 35.0
TRANSFER_MINUTES = 5.0


def Sum_money(distance: float) -> int:
    """Return the fare in yuan for a trip of ``distance`` meters.

    Raises:
        ValueError: If the distance is negative.
    """
    if distance < 0:
        raise ValueError(f"distance must be non-negative, got {distance}")
    km_floor = math.floor(distance / 1000)
    if km_floor > BASE_MAX_KM:
        extra_steps = math.ceil((math.ceil(distance / 1000) - BASE_MAX_KM) / EXTENSION_STEP_KM)
        return BASE_TIERS_KM[-1][1] + extra_steps * EXTENSION_STEP_YUAN
    fare = BASE_TIERS_KM[0][1]
    for lower_km, tier_fare in BASE_TIERS_KM:
        if km_floor >= lower_km:
            fare = tier_fare
    return fare


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate the travel time in minutes.

    Travel time at an average speed of 35 km/h, plus 5 minutes per transfer.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line changes.

    Returns:
        Estimated time in minutes.
    """
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    travel_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return travel_minutes + transfer_count * TRANSFER_MINUTES
