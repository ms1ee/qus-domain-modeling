"""Fare and travel time calculation based on the Beijing Subway fare structure."""

import math

# Distance tiers in kilometers (upper bound inclusive) and the fare in yuan.
# 0-6 km: 3 yuan, 6-12 km: 4 yuan, 12-22 km: 5 yuan, 22-32 km: 6 yuan.
FARE_TIERS = ((6, 3), (12, 4), (22, 5), (32, 6))

# Beyond the last tier, add 1 yuan for every completed 20 km block beyond 32 km.
EXTENSION_STEP_KM = 20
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

    Args:
        distance: Travel distance in meters. Fractional kilometers are rounded up.

    Returns:
        The fare in yuan as an integer.

    Raises:
        ValueError: If the distance is negative.
    """
    km = _billable_km(distance)
    for limit_km, fare in FARE_TIERS:
        if km <= limit_km:
            return fare
    last_limit_km, last_fare = FARE_TIERS[-1]
    extra_km = km - last_limit_km
    # Each completed 20 km block beyond 32 km adds 1 yuan.
    return last_fare + (extra_km // EXTENSION_STEP_KM) * EXTENSION_FARE_STEP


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
