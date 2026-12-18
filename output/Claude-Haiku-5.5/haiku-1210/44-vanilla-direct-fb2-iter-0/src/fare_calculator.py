"""Fare and travel-time calculation for the Beijing Subway.

Fare structure (distance in meters, left-closed / right-open intervals):
    [0, 6 km)        -> 3 yuan
    [6, 12 km)       -> 4 yuan
    [12, 22 km)      -> 5 yuan
    [22, 32 km)      -> 6 yuan
    [32 km, ...)     -> 7 yuan, +1 yuan for every additional 20 km
                        (32-52 km: 7, 52-72 km: 8, ...)
Fractional distances are rounded up to the next whole meter before pricing.
"""

import math


class FareCalculationError(Exception):
    """Raised when a fare cannot be calculated for the given distance."""


# Boundaries in meters.
_TIER_BOUNDARIES_M = (
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
)
_EXTENDED_BASE_M = 32000
_EXTENDED_BASE_FARE = 7
_EXTENDED_STEP_M = 20000

# Estimated travel time parameters.
MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def _to_number(value, name):
    """Convert a value to float, rejecting booleans, None and non-numeric input."""
    if value is None or isinstance(value, bool):
        raise TypeError(f"{name} must be a number")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise TypeError(f"{name} must be a number") from exc
    if math.isnan(number) or math.isinf(number):
        raise ValueError(f"{name} must be a finite number")
    return number


def Sum_money(distance):
    """Return the subway fare in yuan for a distance in meters.

    Args:
        distance: Travelled distance in meters (fractions are rounded up).

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative, NaN or infinite.
    """
    number = _to_number(distance, "distance")
    if number < 0:
        raise ValueError("distance must not be negative")
    meters = math.ceil(number)  # ceiling rounding for fractional distances

    for boundary, fare in _TIER_BOUNDARIES_M:
        if meters < boundary:
            return fare

    # Extended tier: 7 yuan from 32 km, plus 1 yuan per additional 20 km.
    return _EXTENDED_BASE_FARE + (meters - _EXTENDED_BASE_M) // _EXTENDED_STEP_M


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers.

    Returns:
        float: Estimated time in minutes (about 1.5 min/km plus 5 min per transfer).
    """
    meters = _to_number(distance, "distance")
    transfers = _to_number(transfer_count, "transfer_count")
    if meters < 0:
        raise ValueError("distance must not be negative")
    if transfers < 0:
        raise ValueError("transfer_count must not be negative")
    return (meters / 1000.0) * MINUTES_PER_KM + transfers * MINUTES_PER_TRANSFER
