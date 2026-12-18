"""Fare and travel time calculation for the Beijing Subway.

Fare structure (distance in kilometers, rounded up):
    0-6 km    : 3 yuan
    6-12 km   : 4 yuan
    12-22 km  : 5 yuan
    22-32 km  : 6 yuan
    > 32 km   : 6 yuan + 1 yuan for every additional 20 km (or part thereof)
"""

import math

from errors import FareCalculationError

# (upper bound in km, fare in yuan), ordered by distance.
FARE_TIERS = (
    (6, 3),
    (12, 4),
    (22, 5),
    (32, 6),
)
EXTENSION_STEP_KM = 20
EXTENSION_STEP_FARE = 1

# Parameters for the travel time estimate.
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MIN = 4.0


def _validate_distance(distance):
    """Ensure the distance is a finite non-negative number of meters."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise FareCalculationError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance) or distance < 0:
        raise FareCalculationError(f"distance must be a finite non-negative value, got {distance}")


def Sum_money(distance):
    """Calculate the subway fare in yuan for a travel distance.

    Args:
        distance: travel distance in meters.

    Returns:
        Fare in yuan as an integer. Fractional kilometers are rounded up.

    Raises:
        FareCalculationError: if the distance is invalid.
    """
    _validate_distance(distance)
    km = math.ceil(distance / 1000)
    for upper_km, fare in FARE_TIERS:
        if km <= upper_km:
            return fare
    base_km, base_fare = FARE_TIERS[-1]
    extra_km = km - base_km
    steps = math.ceil(extra_km / EXTENSION_STEP_KM)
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
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise FareCalculationError("transfer_count must be a non-negative integer")
    riding_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return riding_minutes + transfer_count * TRANSFER_TIME_MIN
