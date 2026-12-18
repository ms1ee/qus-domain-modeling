"""Fare and travel time calculation based on the Beijing Subway fare structure."""

import math

# Distance tiers as (upper bound in meters, fare in yuan), upper bound inclusive.
# 0-6 km: 3 yuan, 6-12 km: 4 yuan, 12-22 km: 5 yuan, 22-32 km: 6 yuan.
FARE_TIER_LIMITS_M = ((6000, 3), (12000, 4), (22000, 5), (32000, 6))

# Beyond 32 km: 7 yuan on entry, then +1 yuan for every full 20 km beyond 32 km.
EXTENSION_START_M = 32000
EXTENSION_STEP_M = 20000
EXTENSION_FARE_STEP = 1

# Estimated travel parameters.
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MIN = 5.0


def _billable_km(distance):
    """Convert meters to billable kilometers, rounding fractional parts up."""
    if distance < 0:
        raise ValueError("distance cannot be negative")
    return math.ceil(distance / 1000.0)


def Sum_money(distance) -> int:
    """Calculate the subway fare in yuan for a travel distance.

    Tier boundaries are applied to the distance rounded up to whole kilometers
    for the 0-32 km tiers, and to the raw distance in meters beyond 32 km.

    Args:
        distance: Travel distance in meters. Fractional kilometers are rounded up.

    Returns:
        The fare in yuan as an integer.

    Raises:
        ValueError: If the distance is negative.
    """
    km = _billable_km(distance)
    for limit_m, fare in FARE_TIER_LIMITS_M:
        if km * 1000 <= limit_m:
            return fare
    if distance <= EXTENSION_START_M:
        return FARE_TIER_LIMITS_M[-1][1]
    extra_m = distance - EXTENSION_START_M
    return FARE_TIER_LIMITS_M[-1][1] + EXTENSION_FARE_STEP + int(extra_m // EXTENSION_STEP_M) * EXTENSION_FARE_STEP


def calculate_estimated_time(distance, transfer_count) -> float:
    """Estimate the travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        Estimated travel time in minutes as a float.

    Raises:
        ValueError: If the distance or transfer count is negative.
    """
    if distance < 0:
        raise ValueError("distance cannot be negative")
    if transfer_count < 0:
        raise ValueError("transfer_count cannot be negative")
    riding_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return riding_minutes + transfer_count * TRANSFER_TIME_MIN
