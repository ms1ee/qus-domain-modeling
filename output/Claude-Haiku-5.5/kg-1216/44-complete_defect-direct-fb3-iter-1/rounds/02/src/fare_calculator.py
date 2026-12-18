"""Beijing Subway fare calculation and travel time estimation.

Fare structure (distance in meters, fractional meters rounded up):
    0      <= d < 6000    -> 3 yuan    (0-6 km)
    6000   <= d < 12000   -> 4 yuan    (6-12 km)
    12000  <= d < 22000   -> 5 yuan    (12-22 km)
    22000  <= d < 32000   -> 6 yuan    (22-32 km)
    d >= 32000            -> 6 yuan + 1 yuan for every started 20 km beyond 32 km

Tier ranges are half-open: a distance that reaches a tier's lower bound is
charged the fare of that tier. Comparisons are done in integer meters to
avoid floating-point errors.
"""
from __future__ import annotations

import math

# Lower bound (meters, inclusive) of each tier after the first, with its fare.
# The first tier (0 m onwards) costs 3 yuan.
FIRST_TIER_FARE = 3
BASE_FARE_TIERS_M = ((6000, 4), (12000, 5), (22000, 6))
EXTENSION_THRESHOLD_M = 32000
EXTENSION_BASE_FARE = 6
EXTENSION_STEP_M = 20000
EXTENSION_STEP_FARE = 1

# Kilometer-based view of the same structure, kept for reference.
BASE_FARE_TIERS = ((6, 3), (12, 4), (22, 5), (32, 6))
EXTENSION_THRESHOLD_KM = 32
EXTENSION_STEP_KM = 20

# Tolerance (meters) absorbing floating-point noise before ceiling.
_EPSILON_M = 1e-6

AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MINUTES = 5.0


def _validate_distance(distance) -> None:
    """Ensure distance is a finite, non-negative number (meters)."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must be non-negative")


def _ceiling_meters(distance) -> int:
    """Round a distance in meters up to the nearest whole meter, tolerant to float noise."""
    _validate_distance(distance)
    return math.ceil(distance - _EPSILON_M)


def distance_to_ceiling_km(distance: float) -> int:
    """Convert meters to kilometers, rounding fractional kilometers up."""
    meters = _ceiling_meters(distance)
    return -(-meters // 1000)


def Sum_money(distance: float) -> int:
    """Return the subway fare in yuan for a trip of ``distance`` meters.

    Examples:
        5999 m  -> 3 yuan
        6000 m  -> 4 yuan
        12000 m -> 5 yuan
        22000 m -> 6 yuan
        32000 m -> 6 yuan
        32001 m -> 7 yuan
    """
    meters = _ceiling_meters(distance)
    if meters < BASE_FARE_TIERS_M[0][0]:
        return FIRST_TIER_FARE
    for lower_m, fare in reversed(BASE_FARE_TIERS_M):
        if meters >= lower_m and meters < EXTENSION_THRESHOLD_M:
            return fare
    if meters < EXTENSION_THRESHOLD_M:
        return EXTENSION_BASE_FARE
    extra_m = meters - EXTENSION_THRESHOLD_M
    extra_steps = -(-extra_m // EXTENSION_STEP_M)
    return EXTENSION_BASE_FARE + extra_steps * EXTENSION_STEP_FARE


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate travel time in minutes for ``distance`` meters and ``transfer_count`` transfers."""
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    riding_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    transfer_minutes = transfer_count * TRANSFER_TIME_MINUTES
    return round(riding_minutes + transfer_minutes, 2)
