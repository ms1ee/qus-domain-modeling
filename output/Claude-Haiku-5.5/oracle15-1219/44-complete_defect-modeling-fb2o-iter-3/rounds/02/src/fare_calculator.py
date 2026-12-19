"""Fare and travel time calculation for the Beijing Subway.

Fare structure (distance in exact kilometers, half-open tier intervals):
    0 km  <= d < 6 km    : 3 yuan
    6 km  <= d < 12 km   : 4 yuan
    12 km <= d < 22 km   : 5 yuan
    22 km <= d < 32 km   : 6 yuan
    d >= 32 km           : 7 yuan, plus 1 yuan for every further full 20 km
                           beyond 32 km (32-52 km: 7, 52-72 km: 8, ...)
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any


class FareCalculationError(ValueError):
    """Raised when a fare or time cannot be calculated."""


@dataclass(frozen=True)
class FareRule:
    """A distance band and its fare. ``min_km`` is inclusive, ``max_km`` exclusive."""

    min_km: float
    max_km: float
    fare_yuan: int


@dataclass(frozen=True)
class Fare:
    """Result of a fare calculation.

    ``chargeable_distance_km`` holds the exact travelled distance in kilometers
    that the fare was based on.
    """

    amount_yuan: int
    chargeable_distance_km: float


# Progressive fare tiers: [min_km, max_km)
FARE_RULES = (
    FareRule(0, 6, 3),
    FareRule(6, 12, 4),
    FareRule(12, 22, 5),
    FareRule(22, 32, 6),
)
EXTENSION_START_KM = 32
EXTENSION_BASE_FARE = 7
EXTENSION_STEP_KM = 20
EXTENSION_STEP_FARE = 1

# Simple travel time model.
AVERAGE_SPEED_KMH = 35.0
BOARDING_MINUTES = 2.0
MINUTES_PER_TRANSFER = 5.0


def _validate_distance(distance: Any) -> float:
    """Validate a distance in meters and return it as a float."""
    if not isinstance(distance, (int, float)) or isinstance(distance, bool):
        raise FareCalculationError(f"distance must be numeric, got {distance!r}")
    if not math.isfinite(distance) or distance < 0:
        raise FareCalculationError(f"distance must be a non-negative finite number, got {distance!r}")
    return float(distance)


def chargeable_distance_km(distance: float) -> float:
    """Convert meters to exact kilometers used for fare banding."""
    return _validate_distance(distance) / 1000.0


def _fare_for_km(km: float) -> int:
    """Return the fare for an exact distance in kilometers."""
    for rule in FARE_RULES:
        if rule.min_km <= km < rule.max_km:
            return rule.fare_yuan
    full_steps = math.floor((km - EXTENSION_START_KM) / EXTENSION_STEP_KM)
    return EXTENSION_BASE_FARE + full_steps * EXTENSION_STEP_FARE


def calculate_fare(distance: float) -> Fare:
    """Calculate the fare for a distance given in meters.

    Returns:
        A ``Fare`` object containing the amount and the distance used.
    """
    km = chargeable_distance_km(distance)
    return Fare(amount_yuan=_fare_for_km(km), chargeable_distance_km=km)


def Sum_money(distance: float) -> int:
    """Return the subway fare in yuan for ``distance`` meters.

    Args:
        distance: travelled distance in meters.

    Returns:
        Fare in yuan as an integer.

    Raises:
        FareCalculationError: if the distance is invalid.
    """
    return calculate_fare(distance).amount_yuan


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate travel time in minutes.

    The estimate is the in-train travel time at ``AVERAGE_SPEED_KMH``, plus
    a fixed boarding allowance and a fixed penalty per transfer.

    Args:
        distance: travelled distance in meters.
        transfer_count: number of line transfers.

    Returns:
        Estimated time in minutes.
    """
    value = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise FareCalculationError(f"transfer_count must be a non-negative int, got {transfer_count!r}")
    travel_minutes = (value / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return float(BOARDING_MINUTES + travel_minutes + transfer_count * MINUTES_PER_TRANSFER)
