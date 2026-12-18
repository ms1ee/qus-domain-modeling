"""Fare and travel time calculation for Beijing Subway trips.

Fare structure (distances in meters, half-open intervals as written in the PRD):
    [0, 6000)        -> 3 yuan
    [6000, 12000)    -> 4 yuan
    [12000, 22000)   -> 5 yuan
    [22000, 32000)   -> 6 yuan
    [32000, ...)     -> 6 yuan plus 1 yuan for every 20 km block (or part of one)
                        beyond 32 km, counting the block that starts at 32 km

Fractional distances are rounded up to the next whole meter before the tier
is chosen, so any fraction of a meter counts as a full meter.
"""

import math

METERS_PER_KM = 1000

# (exclusive upper bound in meters, fare in yuan). Ordered by distance.
FARE_TIERS = (
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
)
LAST_TIER_UPPER_M = FARE_TIERS[-1][0]
LAST_TIER_FARE = FARE_TIERS[-1][1]
EXTENSION_STEP_M = 20000
EXTENSION_STEP_FARE = 1

# Parameters for the travel time estimate.
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MINUTES = 4.0


def _validate_distance(distance):
    """Validate a distance in meters and return it unchanged."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must not be negative")
    return distance


def ceil_kilometers(distance):
    """Return the distance in meters rounded up to whole kilometres."""
    return math.ceil(_validate_distance(distance) / METERS_PER_KM)


def Sum_money(distance):
    """Calculate the subway fare in yuan for a trip of ``distance`` meters.

    Args:
        distance: trip distance in meters (non-negative).

    Returns:
        Fare as an integer number of yuan.

    Raises:
        TypeError: if distance is not numeric.
        ValueError: if distance is negative, NaN or infinite.
    """
    meters = math.ceil(_validate_distance(distance))
    for upper_m, fare in FARE_TIERS:
        if meters < upper_m:
            return fare
    extra_m = meters - LAST_TIER_UPPER_M
    extra_steps = extra_m // EXTENSION_STEP_M + 1
    return LAST_TIER_FARE + extra_steps * EXTENSION_STEP_FARE


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: trip distance in meters.
        transfer_count: number of line transfers on the trip.

    Returns:
        Estimated travel time in minutes, rounded to two decimals.

    Raises:
        ValueError: if the transfer count is negative or distance is invalid.
    """
    _validate_distance(distance)
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    travel_minutes = (distance / METERS_PER_KM) / AVERAGE_SPEED_KMH * 60.0
    total = travel_minutes + transfer_count * TRANSFER_TIME_MINUTES
    return round(total, 2)
