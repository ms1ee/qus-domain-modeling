"""Fare and travel-time calculation for the Beijing Subway.

Fare structure (distances are left-closed, right-open intervals):
    [0, 6) km      -> 3 yuan
    [6, 12) km     -> 4 yuan
    [12, 22) km    -> 5 yuan
    [22, 32) km    -> 6 yuan
    [32, ...) km   -> 7 yuan, plus 1 yuan for every further 20 km
Fractional distances are rounded up to the next whole meter before tiering.
"""

import math


class FareCalculationError(ValueError):
    """Raised when a distance or transfer count cannot be used for calculation."""


# (lower bound in meters, fare in yuan) for the basic and progressive tiers.
FARE_TIERS = (
    (0, 3),
    (6000, 4),
    (12000, 5),
    (22000, 6),
)
EXTENDED_THRESHOLD_M = 32000
EXTENDED_BASE_FARE = 7
EXTENDED_STEP_M = 20000

MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def _to_meters(distance):
    """Convert a distance to a non-negative float, raising on invalid values."""
    if isinstance(distance, bool):
        raise FareCalculationError("distance must be a number, not a boolean")
    try:
        meters = float(distance)
    except (TypeError, ValueError) as exc:
        raise FareCalculationError(f"distance must be a number, got {distance!r}") from exc
    if math.isnan(meters) or math.isinf(meters):
        raise FareCalculationError("distance must be finite")
    if meters < 0:
        raise FareCalculationError("distance must not be negative")
    return meters


def Sum_money(distance):
    """Calculate the subway fare for a distance.

    Args:
        distance: Travel distance in meters (int or float). Fractional values
            are rounded up to the next whole meter.

    Returns:
        int: Fare in yuan.

    Raises:
        FareCalculationError: If the distance is negative, NaN, infinite or
            not numeric.
    """
    meters = math.ceil(_to_meters(distance))
    fare = FARE_TIERS[0][1]
    for threshold, tier_fare in FARE_TIERS:
        if meters >= threshold:
            fare = tier_fare
    if meters >= EXTENDED_THRESHOLD_M:
        fare = EXTENDED_BASE_FARE + (meters - EXTENDED_THRESHOLD_M) // EXTENDED_STEP_M
    return int(fare)


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of transfers (non-negative integer).

    Returns:
        float: Estimated time in minutes (about 1.5 min per km plus 5 min per transfer).

    Raises:
        FareCalculationError: If the inputs are invalid.
    """
    meters = _to_meters(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise FareCalculationError("transfer_count must be a non-negative integer")
    return (meters / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
