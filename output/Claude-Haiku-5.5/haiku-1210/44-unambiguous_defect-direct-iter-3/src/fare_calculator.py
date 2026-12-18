"""Fare and travel time calculation for the Beijing Subway.

Fare structure (distance in meters):
    0 - 6 km      : 3 yuan
    6 - 12 km     : 4 yuan
    12 - 22 km    : 5 yuan
    22 - 32 km    : 6 yuan
    over 32 km    : 7 yuan, plus 1 yuan for every started 20 km beyond 32 km
Boundary values belong to the higher tier, e.g. exactly 6000 m costs 4 yuan.
"""

import math


class FareError(ValueError):
    """Raised when a fare cannot be calculated from the given input."""


# (lower bound in meters, fare in yuan), applied for distances below 32 km.
FARE_TIERS = (
    (0, 3),
    (6000, 4),
    (12000, 5),
    (22000, 6),
)
EXTENDED_THRESHOLD_METERS = 32000
EXTENDED_BASE_FARE = 7
EXTENDED_STEP_METERS = 20000

AVERAGE_SPEED_KMH = 35.0
BOARDING_MINUTES = 3.0
TRANSFER_MINUTES = 5.0


def _validate_distance(distance):
    """Validate a distance in meters and return it as a float."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise FareError(f"distance must be a number of meters, got {distance!r}")
    value = float(distance)
    if not math.isfinite(value):
        raise FareError(f"distance must be finite, got {distance!r}")
    if value < 0:
        raise FareError(f"distance cannot be negative, got {distance!r}")
    return value


def Sum_money(distance) -> int:
    """Calculate the subway fare in yuan for a travel distance.

    Args:
        distance: Travel distance in meters (int or float).

    Returns:
        The fare in whole yuan.

    Raises:
        FareError: If the distance is invalid.
    """
    meters = _validate_distance(distance)
    if meters >= EXTENDED_THRESHOLD_METERS:
        extra = meters - EXTENDED_THRESHOLD_METERS
        return EXTENDED_BASE_FARE + math.ceil(extra / EXTENDED_STEP_METERS)
    fare = FARE_TIERS[0][1]
    for lower, tier_fare in FARE_TIERS:
        if meters >= lower:
            fare = tier_fare
    return fare


def get_fare_tier(distance) -> str:
    """Return a human-readable description of the fare tier for a distance."""
    meters = _validate_distance(distance)
    if meters < 6000:
        return "Basic tier (0-6 km)"
    if meters < 12000:
        return "Progressive tier (6-12 km)"
    if meters < 22000:
        return "Progressive tier (12-22 km)"
    if meters < 32000:
        return "Progressive tier (22-32 km)"
    return "Extended tier (over 32 km)"


def calculate_estimated_time(distance, transfer_count) -> float:
    """Estimate the travel time in minutes.

    The estimate combines a fixed boarding/waiting time, the in-train time at
    an average operating speed, and a fixed penalty for every transfer.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        Estimated travel time in minutes, rounded to one decimal place.

    Raises:
        ValueError: If the inputs are invalid.
    """
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise ValueError(f"transfer_count must be an integer, got {transfer_count!r}")
    if transfer_count < 0:
        raise ValueError("transfer_count cannot be negative")
    try:
        meters = _validate_distance(distance)
    except FareError as exc:
        raise ValueError(str(exc)) from exc
    travel_minutes = meters / 1000.0 / AVERAGE_SPEED_KMH * 60.0
    total = BOARDING_MINUTES + travel_minutes + TRANSFER_MINUTES * transfer_count
    return round(total, 1)
