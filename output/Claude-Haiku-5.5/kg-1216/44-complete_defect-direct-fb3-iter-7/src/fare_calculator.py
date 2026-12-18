"""Fare and travel time calculation for the Beijing Subway.

Fare structure (distances are rounded up to whole kilometers):
    0-6 km    : 3 yuan
    6-12 km   : 4 yuan
    12-22 km  : 5 yuan
    22-32 km  : 6 yuan
    > 32 km   : 6 yuan plus 1 yuan for every 20 km (or part thereof) beyond 32 km
"""

import math

METERS_PER_KM = 1000.0

# (inclusive upper bound in km, fare in yuan), ascending.
FARE_TIERS_KM = (
    (6, 3),
    (12, 4),
    (22, 5),
    (32, 6),
)
EXTENSION_START_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_STEP_FARE = 1

AVERAGE_SPEED_KMH = 35.0        # average running speed including stops
TRANSFER_TIME_MINUTES = 5.0     # walking and waiting time per transfer


class FareInputError(TypeError, ValueError):
    """Raised for invalid distance input.

    Subclasses both ``TypeError`` (wrong type) and ``ValueError`` (bad value),
    so callers may catch either.
    """


def _validate_distance(distance):
    """Validate a distance in meters.

    Raises:
        FareInputError: If the value is not a finite, non-negative real number.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise FareInputError(f"distance must be a number of meters, got {distance!r}")
    if not math.isfinite(distance):
        raise FareInputError("distance must be finite")
    if distance < 0:
        raise FareInputError("distance must be non-negative")


def Sum_money(distance):
    """Calculate the subway fare for a travel distance.

    Args:
        distance: Travel distance in meters. Fractional kilometers are rounded up
            (ceiling rounding) before the fare tier is looked up.

    Returns:
        int: Fare in yuan.

    Raises:
        FareInputError: If ``distance`` is not numeric, negative or not finite.
    """
    _validate_distance(distance)
    km = math.ceil(distance / METERS_PER_KM)
    if km <= 0:
        return FARE_TIERS_KM[0][1]

    for upper_km, fare in FARE_TIERS_KM:
        if km <= upper_km:
            return fare

    extra_steps = math.ceil((km - EXTENSION_START_KM) / EXTENSION_STEP_KM)
    return FARE_TIERS_KM[-1][1] + extra_steps * EXTENSION_STEP_FARE


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        float: Estimated travel time in minutes, rounded to one decimal place.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise FareInputError("transfer_count must be an integer")
    if transfer_count < 0:
        raise FareInputError("transfer_count must be non-negative")

    travel_minutes = (distance / METERS_PER_KM) / AVERAGE_SPEED_KMH * 60.0
    transfer_minutes = transfer_count * TRANSFER_TIME_MINUTES
    return round(travel_minutes + transfer_minutes, 1)
