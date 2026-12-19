"""Fare and travel-time calculation for Beijing Subway trips.

Fare structure:
    [0, 6 km)        -> 3 yuan
    [6 km, 12 km)    -> 4 yuan
    [12 km, 22 km)   -> 5 yuan
    [22 km, 32 km)   -> 6 yuan
    [32 km, ...)     -> 7 yuan, plus 1 yuan for every further 20 km
"""

import math

# (exclusive upper bound in metres, fare in yuan) for the basic/progressive tiers.
_BASE_TIERS = (
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
)
EXTENSION_START_M = 32000
EXTENSION_STEP_M = 20000
EXTENSION_BASE_FARE = 7

# Travel-time model parameters.
AVERAGE_SPEED_KMH = 35.0
BOARDING_MINUTES = 2.0
TRANSFER_MINUTES = 4.0


def _validate_distance(distance):
    """Validate a distance in metres and return it rounded to the nearest metre."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError(f"distance must be a number of metres, got {type(distance).__name__}")
    if not math.isfinite(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must be non-negative")
    return int(round(distance))


def Sum_money(distance):
    """Return the subway fare (in yuan, int) for a trip of ``distance`` metres.

    Boundary values belong to the higher tier: 6000 m costs 4 yuan,
    12000 m costs 5 yuan, 22000 m costs 6 yuan and 32000 m costs 7 yuan.
    Fractional distances are rounded to the nearest metre first.
    """
    meters = _validate_distance(distance)
    for upper_bound, fare in _BASE_TIERS:
        if meters < upper_bound:
            return fare
    return EXTENSION_BASE_FARE + (meters - EXTENSION_START_M) // EXTENSION_STEP_M


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    The estimate combines the in-train time at an average speed, a fixed
    boarding allowance, and a fixed penalty for every transfer.
    """
    meters = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")

    travel_minutes = (meters / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = BOARDING_MINUTES + travel_minutes + transfer_count * TRANSFER_MINUTES
    return round(total, 1)
