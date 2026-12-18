"""Beijing Subway fare calculation and travel time estimation."""

from __future__ import annotations

import math
from typing import Tuple

# (upper bound in whole kilometers, inclusive; fare in yuan)
FARE_TIERS: Tuple[Tuple[int, int], ...] = ((6, 3), (12, 4), (22, 5), (32, 6))
EXTENSION_START_KM = 32
EXTENSION_STEP_KM = 20

AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MIN = 5.0

# Distances are rounded to this many decimal places (meters) before ceiling
# conversion, so floating-point noise cannot push an exact boundary up a tier.
_DISTANCE_PRECISION_DECIMALS = 6
_EPSILON = 1e-9


def _ceil_kilometers(distance_m: float) -> int:
    """Round a distance in meters up to whole kilometers without float drift.

    Examples:
        6000 -> 6, 6000.5 -> 7, 12000.000000000002 -> 12.
    """
    meters = round(float(distance_m), _DISTANCE_PRECISION_DECIMALS)
    whole_km = int(meters // 1000)
    remainder = meters - whole_km * 1000
    if remainder > _EPSILON:
        whole_km += 1
    return whole_km


def Sum_money(distance: float) -> int:
    """Compute the subway fare in yuan for a travelled distance.

    Distance is rounded up to whole kilometers (ceiling), so any fraction of a
    kilometer counts as the next kilometer.

    Tiers:
        0-6 km: 3 yuan; 6-12 km: 4 yuan; 12-22 km: 5 yuan; 22-32 km: 6 yuan.
        Beyond 32 km: 1 yuan more for every complete 20 km travelled beyond
        32 km (so the surcharge applies at 52 km, 72 km, ...).

    Args:
        distance: Travelled distance in meters.

    Returns:
        Fare in yuan.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative or NaN.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or distance < 0:
        raise ValueError("distance must be a non-negative number of meters")

    km = _ceil_kilometers(distance)
    for upper_km, fare in FARE_TIERS:
        if km <= upper_km:
            return fare
    extra_steps = (km - EXTENSION_START_KM) // EXTENSION_STEP_KM
    return FARE_TIERS[-1][1] + extra_steps


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        Estimated travel time in minutes.

    Raises:
        ValueError: If inputs are negative.
    """
    if distance < 0 or transfer_count < 0:
        raise ValueError("distance and transfer_count must be non-negative")
    travel_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return travel_minutes + transfer_count * TRANSFER_TIME_MIN
