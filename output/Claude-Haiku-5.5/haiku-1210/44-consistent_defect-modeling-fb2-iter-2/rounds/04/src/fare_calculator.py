"""Fare and travel-time calculation for the Beijing Subway.

Fare structure (distance in meters, ceiling-rounded to whole meters), following
the boundary values specified in the PRD:

* 0 < d <= 6 km:          3 yuan   (6000 m -> 3 yuan)
* 6 km < d <= 12 km:      4 yuan   (12000 m -> 4 yuan)
* 12 km < d < 22 km:      5 yuan
* 22 km <= d <= 32 km:    6 yuan   (22000 m -> 6 yuan, 32000 m -> 6 yuan)
* 32 km < d <= 52 km:     7 yuan   (52000 m -> 7 yuan)
* 52 km < d <= 72 km:     8 yuan   (72000 m -> 8 yuan)
* and so on: +1 yuan for every further 20 km beyond 32 km
"""

import math

MINUTES_PER_KILOMETER = 1.5
MINUTES_PER_TRANSFER = 5.0

BASIC_LIMIT_METERS = 6000
SECOND_LIMIT_METERS = 12000
THIRD_LIMIT_METERS = 22000
EXTENDED_START_METERS = 32000
EXTENDED_STEP_METERS = 20000
EXTENDED_BASE_FARE_YUAN = 6


def _validate_distance(distance: float) -> float:
    """Convert and validate a distance in meters."""
    try:
        value = float(distance)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Distance must be numeric, got {distance!r}") from exc
    if math.isnan(value) or math.isinf(value):
        raise ValueError("Distance must be a finite number")
    if value < 0:
        raise ValueError("Distance must not be negative")
    return value


def Sum_money(distance: float) -> int:
    """Calculate the subway fare in yuan for a distance in meters.

    The distance is rounded up to the next whole meter (ceiling rounding), then
    mapped to the fare tier using the PRD boundary values. Extended-tier bands
    are right-closed, so each boundary value stays in the lower band.

    Args:
        distance: Travelled distance in meters.

    Returns:
        Fare in whole yuan.

    Raises:
        ValueError: If the distance is not a valid non-negative number.
    """
    value = _validate_distance(distance)
    meters = math.ceil(value)
    if meters <= BASIC_LIMIT_METERS:
        return 3
    if meters <= SECOND_LIMIT_METERS:
        return 4
    if meters < THIRD_LIMIT_METERS:
        return 5
    if meters <= EXTENDED_START_METERS:
        return 6
    # Over 32 km: bands (32,52] -> 7, (52,72] -> 8, ...
    extra_steps = math.ceil((meters - EXTENDED_START_METERS) / EXTENDED_STEP_METERS)
    return EXTENDED_BASE_FARE_YUAN + int(extra_steps)


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate travel time in minutes.

    Uses about 1.5 minutes per kilometer plus about 5 minutes per transfer.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers.

    Returns:
        Estimated time in minutes.

    Raises:
        ValueError: If the distance or transfer count is invalid.
    """
    value = _validate_distance(distance)
    if transfer_count < 0:
        raise ValueError("Transfer count must not be negative")
    return (value / 1000.0) * MINUTES_PER_KILOMETER + transfer_count * MINUTES_PER_TRANSFER
