"""Fare and travel-time calculation based on the Beijing Subway fare structure."""

import math

# Fare tiers by ceiling-rounded distance in kilometers: (upper bound km, fare yuan).
# 0-6 km: 3 yuan, 6-12 km: 4 yuan, 12-22 km: 5 yuan, 22-32 km: 6 yuan.
FARE_TIERS = ((6, 3), (12, 4), (22, 5), (32, 6))
# Beyond 32 km: +1 yuan for every additional 20 km.
EXTENSION_START_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_FARE_STEP = 1

# Travel-time model parameters.
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MINUTES = 5.0

# Digits kept when converting meters to kilometers before ceiling, so that
# floating-point noise (e.g. 6000.0000000001 m) does not bump a boundary up.
_KM_PRECISION = 9


def _validate_distance(distance):
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or distance < 0:
        raise ValueError("distance must be a non-negative number of meters")


def _ceil_km(distance):
    """Round a distance in meters up to whole kilometers, robust to float noise."""
    if isinstance(distance, int):
        return -(-distance // 1000)
    return math.ceil(round(distance / 1000.0, _KM_PRECISION))


def Sum_money(distance):
    """Compute the subway fare in yuan for a distance given in meters.

    Distances are rounded up to the next whole kilometer before the tier is
    looked up, so any fractional kilometer is charged as a full kilometer.

    Args:
        distance: travelled distance in meters.

    Returns:
        Fare in yuan (int).
    """
    _validate_distance(distance)
    km = _ceil_km(distance)
    for upper_km, fare in FARE_TIERS:
        if km <= upper_km:
            return fare
    extra_km = km - EXTENSION_START_KM
    steps = -(-extra_km // EXTENSION_STEP_KM)
    return FARE_TIERS[-1][1] + steps * EXTENSION_FARE_STEP


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: travelled distance in meters.
        transfer_count: number of line transfers on the route (non-negative).

    Returns:
        Estimated travel time in minutes (float).
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, (int, float)):
        raise TypeError("transfer_count must be a number")
    if math.isnan(transfer_count) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative number")
    riding_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    transfer_minutes = transfer_count * TRANSFER_TIME_MINUTES
    return float(riding_minutes + transfer_minutes)
