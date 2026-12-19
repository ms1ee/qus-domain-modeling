"""Fare and travel-time calculation for Beijing Subway trips."""

import math

# Basic tier: (exclusive upper bound in meters, fare in yuan).
# 0-6 km: 3 yuan; 6-12 km: 4 yuan; 12-22 km: 5 yuan; 22-32 km: 6 yuan.
BASIC_FARE_TABLE = (
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
)

# Extended tier: beyond 32 km, +1 yuan for every further 20 km (rounded up).
EXTENDED_BASE_DISTANCE_M = 32000
EXTENDED_BASE_FARE = 7
EXTENDED_STEP_M = 20000

# Travel time model parameters.
AVERAGE_SPEED_KMH = 35.0
BOARDING_MINUTES = 3.0
TRANSFER_MINUTES = 4.0


def _validate_distance(distance):
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError(f"distance must be a number of meters, got {type(distance).__name__}")
    if not math.isfinite(distance):
        raise ValueError("distance must be finite")
    if distance < 0:
        raise ValueError("distance must not be negative")


def Sum_money(distance):
    """Return the subway fare in yuan for a trip of ``distance`` meters.

    Boundary handling: the distance is rounded up to a whole meter, and a
    distance equal to a tier boundary enters the next tier, so 6000 m costs
    4 yuan, 12000 m costs 5 yuan, 22000 m costs 6 yuan and 32000 m costs 7 yuan.

    Args:
        distance: travelled distance in meters.

    Returns:
        int: fare in yuan.

    Raises:
        TypeError: if distance is not a number.
        ValueError: if distance is negative or not finite.
    """
    _validate_distance(distance)
    meters = math.ceil(distance)
    for upper_bound, fare in BASIC_FARE_TABLE:
        if meters < upper_bound:
            return fare
    extra = meters - EXTENDED_BASE_DISTANCE_M
    steps = max(1, math.ceil(extra / EXTENDED_STEP_M))
    return EXTENDED_BASE_FARE + steps - 1


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    The model combines in-vehicle time at an average speed, a fixed boarding and
    waiting allowance, and an allowance per transfer.

    Args:
        distance: travelled distance in meters.
        transfer_count: number of transfers.

    Returns:
        float: estimated minutes, rounded to one decimal place.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    in_vehicle = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = BOARDING_MINUTES + in_vehicle + TRANSFER_MINUTES * transfer_count
    return round(total, 1)
