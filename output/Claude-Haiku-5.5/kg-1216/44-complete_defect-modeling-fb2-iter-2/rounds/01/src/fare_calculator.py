"""
Fare and travel-time calculation for the Beijing Subway.

Fare structure:
    0-6 km    : 3 yuan
    6-12 km   : 4 yuan
    12-22 km  : 5 yuan
    22-32 km  : 6 yuan
    > 32 km   : +1 yuan for every additional 20 km (or part thereof)

Distances are rounded up to whole kilometers (ceiling rounding) before the
tier lookup, so any fractional kilometer is charged as the next full kilometer.
The rounding is performed in exact integer arithmetic on meters so that
boundary distances such as exactly 6000 m are never pushed into the next tier
by floating-point error.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class FareRule:
    """A distance tier: (min_distance_km, max_distance_km] costs ``fare_yuan``."""

    min_distance_km: float
    max_distance_km: float
    fare_yuan: int


BASE_FARE_RULES: tuple[FareRule, ...] = (
    FareRule(0.0, 6.0, 3),
    FareRule(6.0, 12.0, 4),
    FareRule(12.0, 22.0, 5),
    FareRule(22.0, 32.0, 6),
)
EXTENSION_START_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_STEP_YUAN = 1

METERS_PER_KM = 1000
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MIN = 5.0


def _validate_distance(distance: float) -> None:
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must not be negative")


def _ceil_div(numerator: int, denominator: int) -> int:
    """Exact integer ceiling division for non-negative numerator."""
    return -((-numerator) // denominator)


def ceil_kilometers(distance: float) -> int:
    """Round a distance in meters up to whole kilometers (ceiling rounding).

    Floats are first snapped to the nearest micrometer so that representation
    error cannot turn an exact boundary value into the next kilometer.
    """
    _validate_distance(distance)
    meters = round(float(distance), 6)
    if meters == int(meters):
        return _ceil_div(int(meters), METERS_PER_KM)
    return math.ceil(meters / METERS_PER_KM)


def Sum_money(distance: float) -> int:
    """Return the subway fare in yuan for a travelled distance given in meters."""
    _validate_distance(distance)
    km = ceil_kilometers(distance)
    if km <= 0:
        return BASE_FARE_RULES[0].fare_yuan

    for rule in BASE_FARE_RULES:
        if km <= rule.max_distance_km:
            return rule.fare_yuan

    base_fare = BASE_FARE_RULES[-1].fare_yuan
    extra_km = km - EXTENSION_START_KM
    steps = _ceil_div(extra_km, EXTENSION_STEP_KM)
    return int(base_fare + steps * EXTENSION_STEP_YUAN)


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate travel time in minutes from distance (meters) and transfer count.

    Riding time is derived from an average operating speed; each transfer adds
    a fixed allowance for walking and waiting.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    riding_min = (distance / METERS_PER_KM) / AVERAGE_SPEED_KMH * 60.0
    return round(riding_min + transfer_count * TRANSFER_TIME_MIN, 1)
