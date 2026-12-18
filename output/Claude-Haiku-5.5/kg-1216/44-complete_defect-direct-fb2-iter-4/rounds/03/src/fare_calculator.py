"""Fare and travel time calculation for the Beijing Subway.

Fare structure (distance in kilometers, rounded up to whole kilometers):
    0-6 km    : 3 yuan
    6-12 km   : 4 yuan
    12-22 km  : 5 yuan
    22-32 km  : 6 yuan
    > 32 km   : 6 yuan + 1 yuan for every complete 20 km beyond 32 km
"""

import math

from errors import FareCalculationError, FareTypeError

# (upper bound in km inclusive, fare in yuan), ordered by distance.
FARE_TIERS = (
    (6, 3),
    (12, 4),
    (22, 5),
    (32, 6),
)
EXTENSION_STEP_KM = 20
EXTENSION_STEP_FARE = 1

# Distances are rounded to this many decimal places (in meters) before the
# ceiling operation, so that floating-point noise does not push an exact
# tier boundary into the next tier.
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


def _ceil_kilometers(distance):
    """Return the distance in whole kilometers, rounded up.

    Integer distances use exact integer arithmetic. Float distances are first
    rounded to remove floating-point noise, then rounded up.
    """
    if isinstance(distance, int):
        return -(-distance // 1000)
    meters = round(float(distance), _DISTANCE_PRECISION)
    return math.ceil(meters / 1000)


def Sum_money(distance):
    """Calculate the subway fare in yuan for a travel distance.

    Args:
        distance: travel distance in meters.

    Returns:
        Fare in yuan as an integer. Fractional kilometers are rounded up,
        so any distance beyond a tier boundary belongs to the next tier.
        Beyond 32 km, each complete 20 km adds 1 yuan.

    Raises:
        FareTypeError: if the distance is not a number.
        FareCalculationError: if the distance is negative or not finite.
    """
    _validate_distance(distance)
    km = _ceil_kilometers(distance)
    for upper_km, fare in FARE_TIERS:
        if km <= upper_km:
            return fare
    base_km, base_fare = FARE_TIERS[-1]
    steps = (km - base_km) // EXTENSION_STEP_KM
    return base_fare + steps * EXTENSION_STEP_FARE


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
