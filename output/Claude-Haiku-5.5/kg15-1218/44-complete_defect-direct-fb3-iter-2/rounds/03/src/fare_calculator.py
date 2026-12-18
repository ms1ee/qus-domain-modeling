"""Beijing Subway fare calculation and travel time estimation."""

from __future__ import annotations

import math
from typing import Tuple

# Tier lower bounds in meters and the fare in yuan for that tier, per the PRD
# wording "6-12 kilometers (4 yuan)" etc. A distance equal to a lower bound is
# charged the higher tier.
FARE_TIERS: Tuple[Tuple[int, int], ...] = ((0, 3), (6000, 4), (12000, 5), (22000, 6))
EXTENSION_START_M = 32000
EXTENSION_STEP_KM = 20

AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MIN = 5.0

_DISTANCE_PRECISION_DECIMALS = 6


def _ceil_kilometers(distance_m: float) -> int:
    """Round a distance in meters up to whole kilometers without float drift.

    Examples:
        6000 -> 6, 6000.5 -> 7, 12000.000000000002 -> 12.
    """
    meters = round(float(distance_m), _DISTANCE_PRECISION_DECIMALS)
    whole_km = int(meters // 1000)
    if meters - whole_km * 1000 > 1e-9:
        whole_km += 1
    return whole_km


def Sum_money(distance: float) -> int:
    """Compute the subway fare in yuan for a travelled distance.

    Tiers (lower bound inclusive):
        [0, 6) km: 3 yuan; [6, 12) km: 4 yuan; [12, 22) km: 5 yuan;
        [22, 32) km: 6 yuan; from 32 km on: 6 yuan plus 1 yuan for each
        20 km (or part thereof) beyond 32 km. Fractional kilometers in the
        extension are rounded up.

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

    meters = round(float(distance), _DISTANCE_PRECISION_DECIMALS)
    fare = FARE_TIERS[0][1]
    for lower_m, tier_fare in FARE_TIERS:
        if meters >= lower_m:
            fare = tier_fare

    if meters < EXTENSION_START_M:
        return fare

    extension_km = _ceil_kilometers(meters - EXTENSION_START_M)
    extra_steps = -(-extension_km // EXTENSION_STEP_KM)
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
