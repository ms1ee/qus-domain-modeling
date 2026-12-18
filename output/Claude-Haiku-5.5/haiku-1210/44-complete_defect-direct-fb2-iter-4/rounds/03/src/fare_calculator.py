"""Fare and travel time calculation for the Beijing Subway.

Fare structure (distance in meters, tiers are half-open intervals [lower, upper)):
    0 m   <= d < 6 km    : 3 yuan
    6 km  <= d < 12 km   : 4 yuan
    12 km <= d < 22 km   : 5 yuan
    22 km <= d < 32 km   : 6 yuan
    d >= 32 km           : 6 yuan + 1 yuan for every further (or partial) 20 km,
                           counted on the ceiling-rounded kilometre distance

The fractional kilometre distance is rounded up (ceiling) when computing
the surcharge beyond 32 km.
"""

from __future__ import annotations

import math

__all__ = ["FARE_TIERS_M", "Sum_money", "calculate_estimated_time"]

# (lower bound in meters inclusive, fare in yuan) for the base tiers.
FARE_TIERS_M = ((0, 3), (6000, 4), (12000, 5), (22000, 6))
EXTENSION_BASE_M = 32000
EXTENSION_BASE_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_STEP_YUAN = 1

AVERAGE_SPEED_KMH = 35.0
TRANSFER_MINUTES = 5.0


def distance_to_km_ceil(distance_m: float) -> int:
    """Convert meters to whole kilometres, rounding fractional kilometres up."""
    if distance_m < 0:
        raise ValueError(f"distance must be non-negative, got {distance_m}")
    return math.ceil(distance_m / 1000)


def Sum_money(distance: float) -> int:
    """Return the fare in yuan for a trip of ``distance`` meters.

    Raises:
        ValueError: If the distance is negative.
    """
    if distance < 0:
        raise ValueError(f"distance must be non-negative, got {distance}")
    if distance >= EXTENSION_BASE_M:
        km = distance_to_km_ceil(distance)
        extra_steps = math.ceil((km - EXTENSION_BASE_KM) / EXTENSION_STEP_KM)
        return FARE_TIERS_M[-1][1] + extra_steps * EXTENSION_STEP_YUAN
    fare = FARE_TIERS_M[0][1]
    for lower_m, tier_fare in FARE_TIERS_M:
        if distance >= lower_m:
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
