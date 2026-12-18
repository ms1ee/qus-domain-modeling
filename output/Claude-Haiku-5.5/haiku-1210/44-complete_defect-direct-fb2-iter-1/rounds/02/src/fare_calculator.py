"""Fare and travel-time calculation for Beijing Subway trips."""

import math

# Distance tiers in kilometers (upper bound inclusive) and their fares in yuan.
FARE_TIERS_KM = (
    (6, 3),    # 0-6 km: 3 yuan
    (12, 4),   # 6-12 km: 4 yuan
    (22, 5),   # 12-22 km: 5 yuan
    (32, 6),   # 22-32 km: 6 yuan
)
# Beyond 32 km: 1 extra yuan for every full 20 km travelled beyond 32 km.
EXTENSION_THRESHOLD_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_FARE_STEP = 1

# Simple travel-time model.
AVERAGE_SPEED_KMH = 35.0
TRANSFER_WAIT_MINUTES = 4.0


def Sum_money(distance) -> int:
    """Calculate the subway fare for a trip.

    Fractional kilometers are rounded up (ceiling) before the tier lookup, so a
    trip of 6.1 km is charged as 7 km (4 yuan). Beyond 32 km, the fare increases
    by 1 yuan for every 20 km travelled beyond 32 km, i.e. 32-52 km -> 6 yuan,
    52-72 km -> 7 yuan, 72-92 km -> 8 yuan.

    Args:
        distance: Travelled distance in meters.

    Returns:
        Fare in yuan (int).

    Raises:
        ValueError: If distance is negative or not a finite number.
    """
    if distance is None or not math.isfinite(distance) or distance < 0:
        raise ValueError("distance must be a finite, non-negative number of meters")
    km = math.ceil(distance / 1000)

    for upper_km, fare in FARE_TIERS_KM:
        if km <= upper_km:
            return fare

    # km > 32: one extra yuan for each full 20 km block travelled beyond 32 km.
    increments = (km - EXTENSION_THRESHOLD_KM) // EXTENSION_STEP_KM
    return FARE_TIERS_KM[-1][1] + increments * EXTENSION_FARE_STEP


def calculate_estimated_time(distance, transfer_count) -> float:
    """Estimate the travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line changes on the route.

    Returns:
        Estimated travel time in minutes (float).

    Raises:
        ValueError: If distance or transfer_count is negative.
    """
    if distance < 0 or transfer_count < 0:
        raise ValueError("distance and transfer_count must be non-negative")
    riding_minutes = distance / 1000.0 / AVERAGE_SPEED_KMH * 60.0
    return riding_minutes + transfer_count * TRANSFER_WAIT_MINUTES
