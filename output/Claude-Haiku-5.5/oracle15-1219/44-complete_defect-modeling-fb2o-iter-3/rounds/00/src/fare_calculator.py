"""Fare and travel time calculation for the Beijing Subway.

Fare structure (distance in kilometers, chargeable distance rounded up):
    0 - 6 km     : 3 yuan
    6 - 12 km    : 4 yuan
    12 - 22 km   : 5 yuan
    22 - 32 km   : 6 yuan
    > 32 km      : 6 yuan + 1 yuan for every further 20 km (rounded up)
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any


class FareCalculationError(ValueError):
    """Raised when a fare or time cannot be calculated."""


@dataclass(frozen=True)
class FareRule:
    """A distance band and its fare. ``max_km`` is inclusive."""

    min_km: float
    max_km: float
    fare_yuan: int


@dataclass(frozen=True)
class Fare:
    """Result of a fare calculation."""

    amount_yuan: int
    chargeable_distance_km: int


# Progressive fare tiers (upper bounds inclusive).
FARE_RULES = (
    FareRule(0, 6, 3),
    FareRule(6, 12, 4),
    FareRule(12, 22, 5),
    FareRule(22, 32, 6),
)
EXTENSION_START_KM = 32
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


def chargeable_distance_km(distance: float) -> int:
    """Convert meters to chargeable whole kilometers (ceiling rounding).

    Any fractional part of a kilometer is charged as a full kilometer.
    """
    km = _validate_distance(distance) / 1000.0
    # round() removes floating point noise such as 6.000000000001
    return math.ceil(round(km, 9))


def _fare_for_km(km: int) -> int:
    """Return the fare for an integer chargeable kilometer count."""
    if km <= FARE_RULES[0].max_km:
        return FARE_RULES[0].fare_yuan
    for rule in FARE_RULES:
        if km <= rule.max_km:
            return rule.fare_yuan
    extra_steps = math.ceil((km - EXTENSION_START_KM) / EXTENSION_STEP_KM)
    return FARE_RULES[-1].fare_yuan + extra_steps * EXTENSION_STEP_FARE


def calculate_fare(distance: float) -> Fare:
    """Calculate the fare for a distance given in meters.

    Returns:
        A ``Fare`` object containing the amount and the chargeable distance.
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
