"""Fare calculation and travel-time estimation for Beijing Subway trips.

Fare tiers (distance in meters):
    d <= 6000               -> 3 yuan   (basic tier, 0-6 km)
    6000 < d <= 12000       -> 4 yuan   (6-12 km)
    12000 < d < 22000       -> 5 yuan   (12-22 km)
    22000 <= d <= 32000     -> 6 yuan   (22-32 km)
    d > 32000               -> 6 + ceil((d - 32000) / 20000) yuan
                               (1 yuan more for every additional 20 km, with
                               fractional distances rounded up)

Boundary values follow the PRD examples: 6000 m -> 3 yuan, 12000 m -> 4 yuan,
22000 m -> 6 yuan, 32000 m -> 6 yuan.
"""

import math


class FareCalculationError(ValueError):
    """Raised when a fare or time estimate cannot be computed."""


BASIC_FARE = 3
BASIC_LIMIT_M = 6000
SECOND_TIER_LIMIT_M = 12000
THIRD_TIER_START_M = 22000
EXTENDED_START_M = 32000
EXTENDED_STEP_M = 20000
EXTENDED_STEP_FARE = 1

MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def _validate_distance(distance):
    """Validate that a distance is a non-negative finite number."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise FareCalculationError("Distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance) or distance < 0:
        raise FareCalculationError("Distance must be a finite, non-negative number")
    return float(distance)


def Sum_money(distance):
    """Compute the subway fare (yuan) for a travel distance.

    Args:
        distance: travel distance in meters (int or float).

    Returns:
        int: fare in yuan.

    Raises:
        FareCalculationError: if the distance is invalid.
    """
    d = _validate_distance(distance)
    if d <= BASIC_LIMIT_M:
        return BASIC_FARE
    if d <= SECOND_TIER_LIMIT_M:
        return 4
    if d < THIRD_TIER_START_M:
        return 5
    if d <= EXTENDED_START_M:
        return 6
    extra_steps = math.ceil((d - EXTENDED_START_M) / EXTENDED_STEP_M)
    return 6 + extra_steps * EXTENDED_STEP_FARE


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Uses about 1.5 minutes per kilometre plus about 5 minutes per transfer.

    Args:
        distance: travel distance in meters.
        transfer_count: number of transfers.

    Returns:
        float: estimated travel time in minutes.

    Raises:
        FareCalculationError: if the inputs are invalid.
    """
    d = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) \
            or transfer_count < 0:
        raise FareCalculationError("Transfer count must be a non-negative integer")
    return (d / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
