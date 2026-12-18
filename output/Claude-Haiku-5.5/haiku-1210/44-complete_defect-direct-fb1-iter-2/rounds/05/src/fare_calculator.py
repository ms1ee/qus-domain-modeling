"""Fare calculation for the Beijing Subway.

Fare structure (distance rounded up to whole kilometers):
    0 m (no travel): 0 yuan
    0-6 km:   3 yuan
    6-12 km:  4 yuan
    12-22 km: 5 yuan
    22-32 km: 6 yuan
    >32 km:   6 yuan + 1 yuan per additional 20 km (or part thereof)
"""

import math

# (upper bound in km inclusive, fare in yuan)
FARE_TIERS = [(6, 3), (12, 4), (22, 5), (32, 6)]
BASE_FARE_AT_TOP_TIER = 6
EXTENSION_STEP_KM = 20
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MINUTES = 4.0


def _ceil_km(distance_m):
    """Round a distance in meters up to whole kilometers."""
    if distance_m <= 0:
        return 0
    return int(math.ceil(distance_m / 1000.0))


def Sum_money(distance):
    """Compute the subway fare for a travel distance.

    Args:
        distance: Travel distance in meters (non-negative number).

    Returns:
        int: Fare in yuan. Zero distance means no travel and costs 0 yuan.

    Raises:
        ValueError: If the distance is None, not a number, or negative.
    """
    if distance is None or isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError("distance must be a number of meters")
    if distance < 0 or math.isnan(distance):
        raise ValueError("distance must be non-negative")
    if distance == 0:
        return 0

    km = _ceil_km(distance)
    for upper_km, fare in FARE_TIERS:
        if km <= upper_km:
            return fare
    extra_steps = math.ceil((km - FARE_TIERS[-1][0]) / EXTENSION_STEP_KM)
    return BASE_FARE_AT_TOP_TIER + extra_steps


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        float: Estimated travel time in minutes (unrounded).

    Raises:
        ValueError: If distance is negative or transfer_count is negative.
    """
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    travel = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    transfer = transfer_count * TRANSFER_TIME_MINUTES
    return float(travel + transfer)
