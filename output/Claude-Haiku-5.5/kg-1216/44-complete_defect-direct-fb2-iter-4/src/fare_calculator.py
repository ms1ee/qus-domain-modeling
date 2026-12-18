"""Fare and travel time calculation for the Beijing Subway.

Fare structure (distances in meters, tiers are half-open intervals [lower, upper)):
    0 - 6 km     : 3 yuan
    6 - 12 km    : 4 yuan
    12 - 22 km   : 5 yuan
    22 - 32 km   : 6 yuan
    >= 32 km     : 7 yuan, plus 1 yuan for every further 20 km
                   (32-52 km: 7 yuan, 52-72 km: 8 yuan, ...)
"""

import math

from errors import FareCalculationError, FareTypeError

# Tier thresholds in meters and the fare of each tier, ordered by distance.
# A distance d belongs to the first tier whose upper bound is greater than d.
FARE_TIERS = (
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
)
EXTENSION_START_M = 32000
EXTENSION_STEP_M = 20000
EXTENSION_BASE_FARE = 7
EXTENSION_STEP_FARE = 1

# Distances are rounded to this many decimal places (in meters) so that
# floating-point noise does not move a value across a tier boundary.
_DISTANCE_PRECISION = 6

# Parameters for the travel time estimate.
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MIN = 4.0


def _validate_distance(distance):
    """Ensure the distance is a finite non-negative number of meters.

    Raises:
        FareTypeError: if the value is not a real number.
        FareCalculationError (ValueError): if the value is negative, NaN or infinite.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise FareTypeError(f"distance must be a number of meters, got {type(distance).__name__}")
    if math.isnan(distance) or math.isinf(distance):
        raise FareCalculationError(f"distance must be a finite value, got {distance}")
    if distance < 0:
        raise FareCalculationError(f"distance must be non-negative, got {distance}")


def _normalize_meters(distance):
    """Return the distance in meters with floating-point noise removed."""
    if isinstance(distance, int):
        return distance
    return round(float(distance), _DISTANCE_PRECISION)


def Sum_money(distance):
    """Calculate the subway fare in yuan for a travel distance.

    Args:
        distance: travel distance in meters.

    Returns:
        Fare in yuan as an integer. Tier boundaries are lower-inclusive,
        so exactly 6000 m is already in the 4-yuan tier, and exactly
        32000 m is already in the extension band (7 yuan).

    Raises:
        FareTypeError: if the distance is not a number.
        FareCalculationError: if the distance is negative or not finite.
    """
    _validate_distance(distance)
    meters = _normalize_meters(distance)
    for upper_m, fare in FARE_TIERS:
        if meters < upper_m:
            return fare
    steps = math.floor((meters - EXTENSION_START_M) / EXTENSION_STEP_M) + 1
    return EXTENSION_BASE_FARE + int(steps - 1) * EXTENSION_STEP_FARE


def format_fare(fare):
    """Format a fare value as 'Fare: X yuan'."""
    return f"Fare: {fare} yuan"


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    The estimate is the in-train time at an average speed plus a fixed
    penalty for each transfer.

    Args:
        distance: travel distance in meters.
        transfer_count: number of line transfers.

    Returns:
        Estimated time in minutes as a float.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise FareTypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise FareCalculationError("transfer_count must be non-negative")
    riding_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return riding_minutes + transfer_count * TRANSFER_TIME_MIN
