"""
Fare calculation module for the Beijing Subway.

Fare structure (distance in meters), boundary values charged at the next
higher tier (left-closed, right-open intervals):
    Basic tier:    0-6 km     -> 3 yuan   (below 6000 m)
    Progressive:   6-12 km    -> 4 yuan   (6000 m up to 12000 m)
                   12-22 km   -> 5 yuan   (12000 m up to 22000 m)
                   22-32 km   -> 6 yuan   (22000 m up to 32000 m, inclusive of 32000 m)
    Extended:      over 32 km -> 7 yuan from 32000+ m, plus 1 yuan for every further
                   20 km step (32-52 km: 7 yuan, 52-72 km: 8 yuan, 72-92 km: 9 yuan)

The PRD boundary examples 22000 m -> 6 yuan and 32000 m -> 6 yuan are honoured.
Within the extended tier, each 20 km boundary is charged at the next higher
fare: 52000 m -> 8 yuan, 72000 m -> 9 yuan.
"""

import math

# Distance thresholds in meters.
FIRST_THRESHOLD_M = 6000
SECOND_THRESHOLD_M = 12000
THIRD_THRESHOLD_M = 22000
EXTENDED_THRESHOLD_M = 32000
EXTENDED_STEP_M = 20000

# Estimate: about 1.5 minutes per kilometre and 5 minutes per transfer.
MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


class DistanceError(TypeError, ValueError):
    """Invalid distance value (wrong type, negative, NaN or infinite)."""


def _validate_distance(distance: float) -> float:
    """Validate a distance value in meters and return it as float."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise DistanceError("Distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise DistanceError("Distance must be a finite number")
    if distance < 0:
        raise DistanceError("Distance must not be negative")
    return float(distance)


def Sum_money(distance: float) -> int:
    """
    Calculate the subway fare in yuan for a travelled distance.

    Args:
        distance: Travelled distance in meters.

    Returns:
        Fare in yuan (integer).

    Raises:
        DistanceError: If distance is not a valid number (subclass of both
            TypeError and ValueError).
    """
    d = _validate_distance(distance)
    if d < FIRST_THRESHOLD_M:
        return 3
    if d < SECOND_THRESHOLD_M:
        return 4
    if d < THIRD_THRESHOLD_M:
        return 5
    if d <= EXTENDED_THRESHOLD_M:
        return 6
    # Extended tier: 7 yuan from just above 32 km, +1 yuan per completed
    # 20 km step (left-closed: a boundary is charged at the next higher fare).
    return 7 + math.floor((d - EXTENDED_THRESHOLD_M) / EXTENDED_STEP_M)


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """
    Estimate the travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers.

    Returns:
        Estimated time in minutes (float).

    Raises:
        ValueError: If distance or transfer_count is negative.
    """
    d = _validate_distance(distance)
    if transfer_count < 0:
        raise ValueError("Transfer count must not be negative")
    return (d / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
