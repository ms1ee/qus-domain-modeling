"""Beijing Subway fare calculation.

Fare tiers (distance in meters, left-closed / right-open intervals):
    [0, 6000)          -> 3 yuan
    [6000, 12000)      -> 4 yuan
    [12000, 22000)     -> 5 yuan
    [22000, 32000)     -> 6 yuan
    [32000, ...)       -> 7 yuan, plus 1 yuan for every additional 20 km
                          (32-52 km: 7 yuan, 52-72 km: 8 yuan, ...)

Fractional distances are rounded up to the next whole meter before the tier
lookup (ceiling rounding).
"""

import math

from errors import FareCalculationError

# (exclusive upper bound in meters, fare in yuan) for the fixed tiers.
FIXED_FARE_TIERS = (
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
)
EXTENDED_TIER_START_M = 32000
EXTENDED_TIER_STEP_M = 20000
EXTENDED_TIER_BASE_FARE = 7

WALKING_SPEED_MIN_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def _validate_distance(distance):
    """Validate a distance value and return it as a float."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise FareCalculationError(f"Distance must be a number, got {type(distance).__name__}")
    value = float(distance)
    if math.isnan(value) or math.isinf(value):
        raise FareCalculationError("Distance must be a finite number")
    if value < 0:
        raise FareCalculationError("Distance cannot be negative")
    return value


def Sum_money(distance) -> int:
    """Return the subway fare in yuan for a travel distance given in meters.

    Args:
        distance: travel distance in meters (int or float). Fractions are
            rounded up to the next meter.

    Returns:
        The fare as an integer number of yuan.

    Raises:
        FareCalculationError: if the distance is not a valid non-negative number.
    """
    value = _validate_distance(distance)
    meters = math.ceil(value)

    for upper_bound, fare in FIXED_FARE_TIERS:
        if meters < upper_bound:
            return fare

    # Extended tier: 7 yuan from 32 km, +1 yuan per additional 20 km.
    return EXTENDED_TIER_BASE_FARE + (meters - EXTENDED_TIER_START_M) // EXTENDED_TIER_STEP_M


def calculate_estimated_time(distance, transfer_count) -> float:
    """Estimate the travel time in minutes.

    Uses approximately 1.5 minutes per kilometer plus approximately 5 minutes
    per transfer.

    Args:
        distance: travel distance in meters.
        transfer_count: number of transfers along the route.

    Returns:
        Estimated travel time in minutes (float).

    Raises:
        FareCalculationError: if the arguments are invalid.
    """
    value = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise FareCalculationError("Transfer count must be a non-negative integer")
    return (value / 1000.0) * WALKING_SPEED_MIN_PER_KM + transfer_count * MINUTES_PER_TRANSFER
