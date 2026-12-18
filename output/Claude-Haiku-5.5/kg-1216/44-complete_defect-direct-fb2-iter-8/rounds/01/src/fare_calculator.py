"""Fare and travel time calculation for the Beijing Subway.

Fare structure (distance in kilometers, rounded up for fractional distances):
    0-6 km    : 3 yuan
    6-12 km   : 4 yuan
    12-22 km  : 5 yuan
    22-32 km  : 6 yuan
    > 32 km   : 6 yuan + 1 yuan for every further 20 km (or part thereof)
"""
from __future__ import annotations

import math

# (inclusive upper bound in km, fare in yuan) for the progressive tiers.
FARE_TIERS: list[tuple[int, int]] = [(6, 3), (12, 4), (22, 5), (32, 6)]
EXTENSION_STEP_KM = 20
EXTENSION_FARE_YUAN = 1

# Parameters for the estimated travel time.
AVERAGE_SPEED_KMH = 35.0
TRANSFER_WAIT_MINUTES = 5.0


def Sum_money(distance: int) -> int:
    """Calculate the fare (in yuan) for a trip of ``distance`` meters.

    Fractional kilometers are rounded up (ceiling), so 6.2 km is charged as 7 km.

    Args:
        distance: Trip distance in meters.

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

    km = math.ceil(distance / 1000)
    for upper_km, fare in FARE_TIERS:
        if km <= upper_km:
            return fare

    last_upper, last_fare = FARE_TIERS[-1]
    extra_steps = math.ceil((km - last_upper) / EXTENSION_STEP_KM)
    return last_fare + extra_steps * EXTENSION_FARE_YUAN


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
