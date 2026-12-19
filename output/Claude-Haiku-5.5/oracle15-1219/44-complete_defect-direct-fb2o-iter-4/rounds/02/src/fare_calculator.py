"""Fare and travel time calculation based on the Beijing Subway fare structure.

Fare structure (PRD 2.3 / 4.2):
    0-6 km:       3 yuan
    6-12 km:      4 yuan
    12-22 km:     5 yuan
    22-32 km:     6 yuan
    beyond 32 km: 6 yuan, plus 1 yuan for passing 32 km, plus 1 yuan for
                  every full 20 km travelled beyond 32 km

Distances are rounded up to whole kilometers before the tier lookup, so any
fractional kilometer counts as the next kilometer (ceiling rounding).
"""
import math

# (inclusive upper bound in km, fare in yuan), ordered by distance.
FARE_TIERS = ((6, 3), (12, 4), (22, 5), (32, 6))
EXTENSION_START_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_STEP_FARE = 1

# Average operating speed and average waiting/transfer penalty for time estimates.
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MIN = 3.0


class FareCalculationError(ValueError):
    """Raised when fare or time inputs are invalid."""


def _validate_distance(distance):
    """Validate a distance in meters and return it."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise FareCalculationError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise FareCalculationError("distance must be a finite number")
    if distance < 0:
        raise FareCalculationError("distance must not be negative")
    return distance


def Sum_money(distance):
    """Return the fare in yuan for a travel distance given in meters.

    Args:
        distance: Travel distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        FareCalculationError: If the distance is invalid.
    """
    meters = _validate_distance(distance)
    km = math.ceil(meters / 1000)  # ceiling rounding of fractional kilometers

    for upper_km, fare in FARE_TIERS:
        if km <= upper_km:
            return fare

    # Beyond 32 km: +1 yuan for passing 32 km, then +1 yuan for each full
    # 20 km travelled beyond 32 km.
    full_steps = (km - EXTENSION_START_KM) // EXTENSION_STEP_KM
    return (FARE_TIERS[-1][1] + EXTENSION_STEP_FARE
            + full_steps * EXTENSION_STEP_FARE)


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        float: Estimated time in minutes, rounded to two decimals.

    Raises:
        FareCalculationError: If the inputs are invalid.
    """
    meters = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise FareCalculationError("transfer_count must be a non-negative integer")
    riding = (meters / 1000) / AVERAGE_SPEED_KMH * 60
    minutes = riding + transfer_count * TRANSFER_TIME_MIN
    return round(minutes, 2)
