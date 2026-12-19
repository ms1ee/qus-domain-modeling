"""Fare and travel-time calculation for Beijing Subway trips.

Fare structure (distance rounded up to whole kilometers first):
  0 km (no travel)    : 0 yuan
  0 < km <= 6         : 3 yuan
  6 < km <= 12        : 4 yuan
  12 < km <= 22       : 5 yuan
  22 < km <= 32       : 6 yuan
  km > 32             : 6 yuan plus 1 yuan for every started 20 km beyond 32 km
"""

import math

# (inclusive upper bound in km, fare in yuan)
FARE_TIERS = (
    (6, 3),
    (12, 4),
    (22, 5),
    (32, 6),
)
EXTENSION_START_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_STEP_FARE = 1

AVERAGE_SPEED_KMH = 35.0        # average running speed including stops
TRANSFER_TIME_MINUTES = 5.0     # walking/waiting time per transfer


class FareCalculationError(ValueError, TypeError):
    """Raised when a fare cannot be calculated from the given input."""


def Sum_money(distance):
    """Return the fare in yuan for ``distance`` given in meters.

    Fractional kilometers are rounded up (ceiling rounding). A distance of
    zero means no travel and therefore no fare.

    Raises:
        FareCalculationError: if the distance is not a non-negative number.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise FareCalculationError(f"Distance must be a number, got {distance!r}")
    if math.isnan(distance) or distance < 0:
        raise FareCalculationError(f"Distance must be a non-negative number, got {distance!r}")
    if distance == 0:
        return 0

    kilometers = math.ceil(distance / 1000)
    for upper_km, fare in FARE_TIERS:
        if kilometers <= upper_km:
            return fare

    extra_steps = math.ceil((kilometers - EXTENSION_START_KM) / EXTENSION_STEP_KM)
    return FARE_TIERS[-1][1] + extra_steps * EXTENSION_STEP_FARE


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: total travelled distance in meters.
        transfer_count: number of line transfers.
    """
    if distance < 0 or transfer_count < 0:
        raise FareCalculationError("Distance and transfer count must be non-negative")
    riding_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return riding_minutes + transfer_count * TRANSFER_TIME_MINUTES
