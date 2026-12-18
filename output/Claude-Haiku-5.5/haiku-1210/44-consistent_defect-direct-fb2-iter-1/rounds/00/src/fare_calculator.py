"""Fare calculation and travel time estimation for the Beijing Subway.

Fare structure (distances in meters, intervals are left-open/right-closed
as required by the boundary examples of the PRD):
    * up to 6 km ............................ 3 yuan
    * 6 km (exclusive) to 12 km (inclusive) .. 4 yuan
    * 12 km (inclusive) to 22 km (exclusive) . 5 yuan
    * 22 km (inclusive) to 32 km (inclusive) . 6 yuan
    * over 32 km ............................ 6 yuan + 1 yuan per started 20 km
Boundary examples: 6000 m -> 3, 12000 m -> 4, 22000 m -> 6, 32000 m -> 6.
Fractional distances are rounded up to the next tier (ceiling rounding).
"""

import math

BASE_FARE_YUAN = 3
MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0

EXTENDED_START_M = 32000
EXTENDED_STEP_M = 20000


class FareError(ValueError):
    """Raised when a fare cannot be calculated for the given input."""


def Sum_money(distance):
    """Return the fare in yuan for a travel distance.

    Args:
        distance: Travel distance in meters (int or float).

    Returns:
        int: Fare in yuan.

    Raises:
        FareError: If the distance is not a valid non-negative number.
    """
    try:
        value = float(distance)
    except (TypeError, ValueError) as exc:
        raise FareError(f"Invalid distance for fare calculation: {distance!r}") from exc
    if math.isnan(value) or value < 0:
        raise FareError(f"Distance must be a non-negative number of meters: {distance!r}")

    if value <= 6000:
        return 3
    if value <= 12000:
        return 4
    if value < 22000:
        return 5
    if value <= EXTENDED_START_M:
        return 6
    # Extended tier: +1 yuan for every started 20 km beyond 32 km (ceiling rounding).
    extra_steps = math.ceil((value - EXTENDED_START_M) / EXTENDED_STEP_M)
    return 6 + extra_steps


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of transfers.

    Returns:
        float: Estimated time in minutes (about 1.5 min per km plus 5 min per transfer).

    Raises:
        ValueError: If inputs are negative.
    """
    if distance < 0:
        raise ValueError("Distance must not be negative")
    if transfer_count < 0:
        raise ValueError("Transfer count must not be negative")
    return float(distance) / 1000.0 * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
