"""Fare and travel-time calculation for the Beijing Subway.

Fare structure (distances are rounded up to whole kilometers):
    0-6 km    : 3 yuan
    6-12 km   : 4 yuan
    12-22 km  : 5 yuan
    22-32 km  : 6 yuan
    >32 km    : 6 yuan + 1 yuan for every further 20 km (or part thereof)
"""

import math
from typing import List, Tuple

# (inclusive upper bound in km, fare in yuan) for the progressive tiers.
FARE_TIERS: List[Tuple[int, int]] = [
    (6, 3),
    (12, 4),
    (22, 5),
    (32, 6),
]
EXTENSION_START_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_YUAN_PER_STEP = 1

# Average operating speed used for time estimation, in km/h.
AVERAGE_SPEED_KM_PER_HOUR = 35.0
# Average time spent on a transfer, in minutes.
TRANSFER_TIME_MINUTES = 4.0

# Tolerance (in km, i.e. 1 mm) absorbing floating-point noise before rounding up.
_KM_EPSILON = 1e-6


def round_up_distance_km(distance_m: float) -> float:
    """Convert meters to kilometers and round up to the next whole kilometer.

    A tiny tolerance is applied so that floating-point noise (for example
    6000.0000001 m) does not push an exact tier boundary into the next tier.

    Args:
        distance_m: Distance in meters (non-negative).

    Returns:
        The rounded-up distance in kilometers as a float.

    Raises:
        ValueError: If the distance is negative.
    """
    if distance_m < 0:
        raise ValueError("Distance must be non-negative")
    km = distance_m / 1000.0
    return float(math.ceil(km - _KM_EPSILON))


def Sum_money(distance: float) -> int:
    """Calculate the subway fare in yuan for a distance given in meters.

    Args:
        distance: Travel distance in meters.

    Returns:
        The fare in yuan.

    Raises:
        ValueError: If the distance is negative.
    """
    if distance is None or distance < 0:
        raise ValueError("Distance must be a non-negative number of meters")
    km = int(round_up_distance_km(distance))
    for max_km, fare in FARE_TIERS:
        if km <= max_km:
            return fare
    base_fare = FARE_TIERS[-1][1]
    steps = math.ceil((km - EXTENSION_START_KM) / EXTENSION_STEP_KM)
    return base_fare + steps * EXTENSION_YUAN_PER_STEP


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        Estimated time in minutes, rounded to two decimals.

    Raises:
        ValueError: If the distance or transfer count is negative.
    """
    if distance < 0:
        raise ValueError("Distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("Transfer count must be non-negative")
    riding_minutes = (distance / 1000.0) / AVERAGE_SPEED_KM_PER_HOUR * 60.0
    total = riding_minutes + transfer_count * TRANSFER_TIME_MINUTES
    return round(total, 2)
