"""Fare calculation based on the Beijing Subway fare structure.

Fare tiers (distance measured in kilometers, fractional kilometers rounded up):
    0-6 km: 3 yuan, 6-12 km: 4 yuan, 12-22 km: 5 yuan, 22-32 km: 6 yuan
    above 32 km: 6 yuan plus 1 yuan for every further 20 km (or part thereof)

This module is self-contained (no project-internal imports) so it can be used
both as ``src.fare_calculator`` and as the top-level module ``fare_calculator``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Tuple


class FareCalculationError(ValueError):
    """Raised when a fare cannot be calculated from the given input."""


@dataclass(frozen=True)
class FareRule:
    """Fare for a distance band (kilometers)."""

    min_km: float
    max_km: float
    fare_yuan: int


FARE_RULES: Tuple[FareRule, ...] = (
    FareRule(0.0, 6.0, 3),
    FareRule(6.0, 12.0, 4),
    FareRule(12.0, 22.0, 5),
    FareRule(22.0, 32.0, 6),
)
EXTENSION_START_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_STEP_FARE = 1

# Travel model used for time estimation.
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MINUTES = 5.0


def get_fare_rules() -> Tuple[FareRule, ...]:
    """Return the configured base fare bands."""
    return FARE_RULES


def _validate_distance(distance: float) -> float:
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise FareCalculationError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise FareCalculationError("distance must be a finite number")
    if distance < 0:
        raise FareCalculationError("distance cannot be negative")
    return float(distance)


def ceil_kilometers(distance: float) -> int:
    """Convert meters to whole kilometers, rounding fractional kilometers up."""
    return int(math.ceil(_validate_distance(distance) / 1000.0))


def Sum_money(distance: float) -> int:
    """Return the fare in yuan for a trip of ``distance`` meters."""
    km = ceil_kilometers(distance)
    for rule in FARE_RULES:
        if km <= rule.max_km:
            return rule.fare_yuan
    extra_km = km - EXTENSION_START_KM
    steps = (extra_km + EXTENSION_STEP_KM - 1) // EXTENSION_STEP_KM
    return FARE_RULES[-1].fare_yuan + steps * EXTENSION_STEP_FARE


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate travel time in minutes for ``distance`` meters with ``transfer_count`` transfers."""
    meters = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise FareCalculationError("transfer_count must be a non-negative integer")
    running_minutes = (meters / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return running_minutes + transfer_count * TRANSFER_TIME_MINUTES
