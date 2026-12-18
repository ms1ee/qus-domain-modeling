"""Fare and travel time calculation based on the Beijing Subway fare structure."""

import math

# Fare tiers on the distance rounded up to whole kilometers, as
# (lower bound in km, fare in yuan), lower bound inclusive.
# 0-6 km: 3 yuan, 6-12 km: 4 yuan, 12-22 km: 5 yuan, 22-32 km: 6 yuan.
FARE_TIERS_KM = ((0, 3), (6, 4), (12, 5), (22, 6))

# Beyond 32000 m: 7 yuan on entry, then +1 yuan for every full 20 km beyond 32 km.
EXTENSION_START_M = 32000
EXTENSION_STEP_M = 20000
EXTENSION_FARE_STEP = 1
EXTENSION_BASE_FARE = 7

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

    Args:
        distance: Travel distance in meters. Fractional kilometers are rounded up.

    Returns:
        The fare in yuan as an integer.

    Raises:
        ValueError: If the distance is negative.
    """
    if distance < 0:
        raise ValueError("distance cannot be negative")
    if distance > EXTENSION_START_M:
        extra_m = distance - EXTENSION_START_M
        return EXTENSION_BASE_FARE + int(extra_m // EXTENSION_STEP_M) * EXTENSION_FARE_STEP
    km = _billable_km(distance)
    fare = FARE_TIERS_KM[0][1]
    for lower_km, tier_fare in FARE_TIERS_KM:
        if km >= lower_km:
            fare = tier_fare
    return fare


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
