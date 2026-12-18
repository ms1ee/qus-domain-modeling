"""Fare and travel-time calculation for Beijing Subway trips."""

import math

# Distance tiers in kilometers. Each tier covers [lower, upper); a distance that
# reaches a tier boundary is charged at the next tier.
FARE_TIERS_KM = (
    (0, 3),    # [0, 6) km: 3 yuan
    (6, 4),    # [6, 12) km: 4 yuan
    (12, 5),   # [12, 22) km: 5 yuan
    (22, 6),   # [22, 32) km: 6 yuan
)
# From 32 km onward: base fare 7 yuan, plus 1 yuan for every further 20 km.
EXTENSION_THRESHOLD_KM = 32
EXTENSION_BASE_FARE = 7
EXTENSION_STEP_KM = 20
EXTENSION_FARE_STEP = 1

# Simple travel-time model.
AVERAGE_SPEED_KMH = 35.0
TRANSFER_WAIT_MINUTES = 4.0


def Sum_money(distance) -> int:
    """Calculate the subway fare for a trip.

    Tiers are half-open intervals in kilometers:
        [0, 6) -> 3 yuan, [6, 12) -> 4 yuan, [12, 22) -> 5 yuan, [22, 32) -> 6 yuan.
    From 32 km onward the fare is 7 yuan plus 1 yuan for every further 20 km,
    i.e. 32-52 km -> 7 yuan, 52-72 km -> 8 yuan.

    Args:
        distance: Travelled distance in meters.

    Returns:
        Fare in yuan (int).

    Raises:
        ValueError: If distance is negative or not a finite number.
    """
    if distance is None or not math.isfinite(distance) or distance < 0:
        raise ValueError("distance must be a finite, non-negative number of meters")
    km = distance / 1000

    for lower_km, fare in FARE_TIERS_KM[::-1]:
        if km >= lower_km:
            if km >= EXTENSION_THRESHOLD_KM:
                break
            return fare

    if km < EXTENSION_THRESHOLD_KM:
        return FARE_TIERS_KM[0][1]

    steps = math.floor((km - EXTENSION_THRESHOLD_KM) / EXTENSION_STEP_KM)
    return EXTENSION_BASE_FARE + steps * EXTENSION_FARE_STEP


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
