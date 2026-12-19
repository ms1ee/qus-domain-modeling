"""Fare and travel-time calculation for Beijing Subway trips.

Fare structure (distance rounded up to whole kilometers first):
  0 < km <= 6         : 3 yuan
  6 < km <= 12        : 4 yuan
  12 < km <= 22       : 5 yuan
  22 < km <= 32       : 6 yuan
  km > 32             : 6 yuan plus 1 yuan for every started 20 km beyond 32 km
"""

import math
import numbers
from fractions import Fraction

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


def _validate_non_negative_finite(value, name):
    """Ensure ``value`` is a finite, non-negative real number (not a bool)."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise FareCalculationError(f"{name} must be a number, got {value!r}")
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        raise FareCalculationError(f"{name} must be a finite number, got {value!r}")
    if value < 0:
        raise FareCalculationError(f"{name} must be non-negative, got {value!r}")


def _ceil_kilometers(distance_m):
    """Round a distance in meters up to whole kilometers using exact arithmetic."""
    return math.ceil(Fraction(distance_m) / 1000)


def Sum_money(distance):
    """Return the fare in yuan for ``distance`` given in meters.

    Fractional kilometers are rounded up (ceiling rounding).

    Raises:
        FareCalculationError: if the distance is not a finite, non-negative number.
    """
    _validate_non_negative_finite(distance, "Distance")

    kilometers = _ceil_kilometers(distance)
    for upper_km, fare in FARE_TIERS:
        if kilometers <= upper_km:
            return fare

    extra_steps = math.ceil(Fraction(kilometers - EXTENSION_START_KM, EXTENSION_STEP_KM))
    return FARE_TIERS[-1][1] + extra_steps * EXTENSION_STEP_FARE


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: total travelled distance in meters.
        transfer_count: number of line transfers.

    Raises:
        FareCalculationError: if the inputs are invalid.
    """
    _validate_non_negative_finite(distance, "Distance")
    _validate_non_negative_finite(transfer_count, "Transfer count")
    riding_minutes = (float(distance) / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return riding_minutes + transfer_count * TRANSFER_TIME_MINUTES
