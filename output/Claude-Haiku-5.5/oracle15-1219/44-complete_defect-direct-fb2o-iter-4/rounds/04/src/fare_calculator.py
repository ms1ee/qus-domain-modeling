"""Fare and travel time calculation based on the Beijing Subway fare structure.

Fare structure (PRD 2.3 / 4.2), applied to the distance rounded UP to whole
kilometers (ceiling rounding). Tiers are lower-bound inclusive, so a distance
that reaches a tier's lower bound belongs to that tier:

    km <  6           : 3 yuan   (0-6 km)
    6  <= km < 12    : 4 yuan   (6-12 km)
    12 <= km < 22    : 5 yuan   (12-22 km)
    22 <= km < 32    : 6 yuan   (22-32 km)
    km >= 32         : 6 yuan + 1 yuan for every 20 km (or part thereof) beyond 32 km
"""
import math

# (exclusive upper bound in km, fare in yuan), ordered by distance.
FARE_TIERS = ((6, 3), (12, 4), (22, 5), (32, 6))
EXTENSION_START_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_STEP_FARE = 1

# Average operating speed and average waiting/transfer penalty for time estimates.
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MIN = 3.0


class FareCalculationError(ValueError):
    """Base error for invalid fare or time inputs."""


class InvalidDistanceError(FareCalculationError):
    """Raised when a distance value is negative or not finite."""


def _validate_distance(distance):
    """Validate a distance in meters.

    Raises:
        TypeError: If the distance is not a real number.
        InvalidDistanceError: If the distance is negative, NaN or infinite.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise InvalidDistanceError("distance must be a finite number")
    if distance < 0:
        raise InvalidDistanceError("distance must not be negative")
    return distance


def Sum_money(distance):
    """Return the fare in yuan for a travel distance given in meters.

    The distance is rounded up to whole kilometers first, then mapped to a
    lower-bound-inclusive fare tier.

    Args:
        distance: Travel distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If the distance is not a number.
        InvalidDistanceError: If the distance is negative or not finite.
    """
    meters = _validate_distance(distance)
    km = math.ceil(meters / 1000)  # ceiling rounding of fractional kilometers

    for upper_km, fare in FARE_TIERS:
        if km < upper_km:
            return fare

    extra_km = km - EXTENSION_START_KM
    extra_steps = math.ceil(extra_km / EXTENSION_STEP_KM)
    return FARE_TIERS[-1][1] + extra_steps * EXTENSION_STEP_FARE


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        float: Estimated time in minutes, rounded to two decimals.

    Raises:
        TypeError: If distance or transfer_count has the wrong type.
        InvalidDistanceError: If the distance is invalid.
        FareCalculationError: If transfer_count is negative.
    """
    meters = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise FareCalculationError("transfer_count must be non-negative")
    riding = (meters / 1000) / AVERAGE_SPEED_KMH * 60
    minutes = riding + transfer_count * TRANSFER_TIME_MIN
    return round(minutes, 2)
