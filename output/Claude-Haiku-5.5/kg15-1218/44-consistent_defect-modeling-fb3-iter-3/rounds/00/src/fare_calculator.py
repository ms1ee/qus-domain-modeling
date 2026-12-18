"""
Fare calculation module for the Beijing Subway.

Fare structure (distance in meters):
    Basic tier:    0-6 km     -> 3 yuan
    Progressive:   6-12 km    -> 4 yuan
                   12-22 km   -> 5 yuan
                   22-32 km   -> 6 yuan
    Extended:      over 32 km -> 6 yuan plus 1 yuan for every further 20 km
                   (32-52 km: 7 yuan, 52-72 km: 8 yuan, ...)

Boundary rule (as specified by the PRD examples):
    6000 m  -> 3 yuan, 12000 m -> 4 yuan, 22000 m -> 6 yuan, 32000 m -> 6 yuan.
    Fractional distances beyond the 32 km threshold are rounded up to the
    next 20 km increment.
"""

import math

# Distance thresholds in meters.
FIRST_THRESHOLD_M = 6000
SECOND_THRESHOLD_M = 12000
THIRD_THRESHOLD_M = 22000
EXTENDED_THRESHOLD_M = 32000
EXTENDED_STEP_M = 20000

# Walking speed of the estimate: about 1.5 minutes per kilometre and 5 minutes per transfer.
MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def _validate_distance(distance: float) -> float:
    """Validate a distance value in meters and return it as float."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("Distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("Distance must be a finite number")
    if distance < 0:
        raise ValueError("Distance must not be negative")
    return float(distance)


def Sum_money(distance: float) -> int:
    """
    Calculate the subway fare in yuan for a travelled distance.

    Args:
        distance: Travelled distance in meters.

    Returns:
        Fare in yuan (integer).

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative, NaN, or infinite.
    """
    d = _validate_distance(distance)
    if d <= FIRST_THRESHOLD_M:
        return 3
    if d <= SECOND_THRESHOLD_M:
        return 4
    if d < THIRD_THRESHOLD_M:
        return 5
    if d <= EXTENDED_THRESHOLD_M:
        return 6
    # Extended tier: fractional increments are rounded up.
    increments = math.ceil((d - EXTENDED_THRESHOLD_M) / EXTENDED_STEP_M)
    return 6 + increments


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
