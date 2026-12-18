"""Beijing Subway fare calculation and travel time estimation.

Fare structure (distances in meters):
    [0, 6000)          -> 3 yuan
    [6000, 12000)      -> 4 yuan
    [12000, 22000)     -> 5 yuan
    [22000, 32000)     -> 6 yuan
    [32000, ...)       -> 7 yuan, plus 1 yuan for every further 20 km
Boundary values belong to the higher tier, so 6000 m costs 4 yuan,
12000 m costs 5 yuan, 22000 m costs 6 yuan and 32000 m costs 7 yuan.
Fractional distances are handled by the same comparisons, and extended
distances are counted in whole 20 km steps (rounded down).
"""

from __future__ import annotations

import math

# (lower bound in meters inclusive, fare in yuan), in ascending order.
BASE_FARE_TIERS: tuple[tuple[int, int], ...] = (
    (0, 3),
    (6000, 4),
    (12000, 5),
    (22000, 6),
)
EXTENDED_THRESHOLD_M = 32000
EXTENDED_BASE_FARE = 7
EXTENDED_STEP_M = 20000

AVERAGE_SPEED_KMH = 35.0        # average operating speed including dwell time
TRANSFER_TIME_MIN = 5.0         # average walking and waiting time per transfer


def _validate_distance(distance: float) -> float:
    """Validate a distance in meters and return it as float."""
    if isinstance(distance, bool):
        raise TypeError("Distance must be a number")
    try:
        value = float(distance)
    except (TypeError, ValueError) as exc:
        raise TypeError("Distance must be a number") from exc
    if math.isnan(value) or math.isinf(value):
        raise ValueError("Distance must be a finite number")
    if value < 0:
        raise ValueError("Distance must be non-negative")
    return value


def Sum_money(distance: float) -> int:
    """Calculate the subway fare for a distance.

    Args:
        distance: Travel distance in meters.

    Returns:
        The fare in yuan.
    """
    value = _validate_distance(distance)
    if value >= EXTENDED_THRESHOLD_M:
        steps = int(math.floor((value - EXTENDED_THRESHOLD_M) / EXTENDED_STEP_M))
        return EXTENDED_BASE_FARE + steps
    fare = BASE_FARE_TIERS[0][1]
    for lower_bound, tier_fare in BASE_FARE_TIERS:
        if value >= lower_bound:
            fare = tier_fare
    return fare


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate the travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        The estimated travel time in minutes, rounded to two decimals.
    """
    value = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    riding_minutes = value / 1000.0 / AVERAGE_SPEED_KMH * 60.0
    return round(riding_minutes + transfer_count * TRANSFER_TIME_MIN, 2)
