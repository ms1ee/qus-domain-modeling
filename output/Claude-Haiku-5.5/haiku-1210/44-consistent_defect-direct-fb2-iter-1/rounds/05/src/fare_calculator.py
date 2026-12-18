"""Fare calculation and travel time estimation for the Beijing Subway.

Fare structure (distances in meters, left-closed / right-open intervals:
a boundary value belongs to the next higher price tier):
    * [0, 6000)            -> 3 yuan
    * [6000, 12000)        -> 4 yuan
    * [12000, 22000)       -> 5 yuan
    * [22000, 32000)       -> 6 yuan
    * [32000, ...)         -> 7 yuan, plus 1 yuan for every further 20 km
                              (32-52 km: 7, 52-72 km: 8, ...)
Fractional distances are rounded up (ceiling) to the next whole meter before
the tier is looked up.
"""

import math

BASE_FARE_YUAN = 3
MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0

# (lower bound in meters, fare in yuan) for the fixed tiers, ascending.
FARE_TIERS = (
    (0, 3),
    (6000, 4),
    (12000, 5),
    (22000, 6),
)
EXTENDED_START_M = 32000
EXTENDED_BASE_FARE = 7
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
    if math.isnan(value) or math.isinf(value) or value < 0:
        raise FareError(f"Distance must be a finite non-negative number of meters: {distance!r}")

    meters = math.ceil(value)

    if meters >= EXTENDED_START_M:
        steps = (meters - EXTENDED_START_M) // EXTENDED_STEP_M
        return EXTENDED_BASE_FARE + int(steps)

    fare = FARE_TIERS[0][1]
    for lower, tier_fare in FARE_TIERS:
        if meters >= lower:
            fare = tier_fare
    return fare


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
