"""Beijing Subway fare calculation and travel time estimation.

Fare structure (distance in meters):
    0      < d <= 6000   -> 3 yuan
    6000   < d <= 12000  -> 4 yuan
    12000  < d <= 22000  -> 5 yuan
    22000  < d <= 32000  -> 6 yuan
    d > 32000            -> 6 yuan + 1 yuan for every started 20 km beyond 32 km

Fractional kilometers are rounded up (ceiling), so any distance that exceeds
a boundary by even a fraction of a kilometer falls into the next tier.
All boundary comparisons are done in integer meters to avoid floating-point
errors (e.g. 12000.0000000002 m must not be treated as crossing 12 km).
"""
from __future__ import annotations

import math

# Tier boundaries in meters (inclusive upper bound) and their fares in yuan.
BASE_FARE_TIERS_M = ((6000, 3), (12000, 4), (22000, 5), (32000, 6))
EXTENSION_THRESHOLD_M = 32000
EXTENSION_STEP_M = 20000
EXTENSION_STEP_FARE = 1

# Keep the kilometer-based constants for backward compatibility.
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

    Boundaries are upper-inclusive: exactly 6000 m costs 3 yuan, 6001 m costs
    4 yuan. Beyond 32 km, 1 yuan is added for every started 20 km.
    """
    meters = _ceiling_meters(distance)
    for limit_m, fare in BASE_FARE_TIERS_M:
        if meters <= limit_m:
            return fare
    base_fare = BASE_FARE_TIERS_M[-1][1]
    extra_m = meters - EXTENSION_THRESHOLD_M
    extra_steps = -(-extra_m // EXTENSION_STEP_M)
    return base_fare + extra_steps * EXTENSION_STEP_FARE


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
