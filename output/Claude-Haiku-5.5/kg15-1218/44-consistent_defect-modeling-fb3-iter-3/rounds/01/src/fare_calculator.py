"""
Fare calculation module for the Beijing Subway.

Fare structure (distance rounded up to whole kilometres):
    Basic tier:    0-6 km      -> 3 yuan
    Progressive:   6-12 km     -> 4 yuan
                   12-22 km    -> 5 yuan
                   22-32 km    -> 6 yuan
    Extended:      over 32 km  -> 6 yuan plus 1 yuan for every further 20 km
                   (32-52 km: 7 yuan, 52-72 km: 8 yuan, ...)

Boundary rule (left-closed, right-open): a boundary value is charged at the
next higher fare tier. Fractional distances are rounded up to the next whole
kilometre before the tier is selected.
"""

import math

# Distance thresholds in whole kilometres (after ceiling rounding).
FIRST_THRESHOLD_KM = 6
SECOND_THRESHOLD_KM = 12
THIRD_THRESHOLD_KM = 22
EXTENDED_THRESHOLD_KM = 32
EXTENDED_STEP_KM = 20

# Estimate: about 1.5 minutes per kilometre and 5 minutes per transfer.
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
    km = math.ceil(d / 1000.0)
    if km < FIRST_THRESHOLD_KM:
        return 3
    if km < SECOND_THRESHOLD_KM:
        return 4
    if km < THIRD_THRESHOLD_KM:
        return 5
    if km <= EXTENDED_THRESHOLD_KM:
        return 6
    # Extended tier: every started 20 km beyond 32 km adds one yuan.
    return 6 + math.ceil((km - EXTENDED_THRESHOLD_KM) / EXTENDED_STEP_KM)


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
