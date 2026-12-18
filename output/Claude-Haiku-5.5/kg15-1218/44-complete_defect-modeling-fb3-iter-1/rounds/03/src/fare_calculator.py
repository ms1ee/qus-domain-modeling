"""Beijing Subway fare calculation.

Fare structure (applied to the travelled distance rounded UP to whole kilometres):
    0-5 km      : 3 yuan    (band lower bound inclusive, upper bound exclusive)
    6-11 km     : 4 yuan
    12-21 km    : 5 yuan
    22-31 km    : 6 yuan
    32 km and up: 7 yuan, plus 1 yuan for every further 20 km (or part thereof)

Fractional kilometres are rounded up (ceiling) before the band is determined.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Tuple


class FareError(ValueError):
    """Raised when a fare cannot be calculated for the given input."""


@dataclass(frozen=True)
class FareTier:
    """A distance band (in whole billed kilometres) and its flat fare.

    The band covers billed kilometres ``min_distance_km <= billed < max_distance_km``.
    """

    min_distance_km: float
    max_distance_km: float
    fare_yuan: int


@dataclass(frozen=True)
class Fare:
    """Result of a fare calculation."""

    amount_yuan: int
    distance_km: float
    rounded_up: bool


FARE_TIERS: Tuple[FareTier, ...] = (
    FareTier(0.0, 6.0, 3),
    FareTier(6.0, 12.0, 4),
    FareTier(12.0, 22.0, 5),
    FareTier(22.0, 32.0, 6),
)
EXTENSION_THRESHOLD_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_STEP_FARE = 1
EXTENSION_BASE_FARE = 7


def calculate_fare(distance: float) -> Fare:
    """Compute the fare for a travelled distance.

    Args:
        distance: Travelled distance in meters.

    Returns:
        A Fare describing the amount in yuan, the original distance in km and
        whether the distance was rounded up.

    Raises:
        FareError: If the distance is not a finite non-negative number.
    """
    if distance is None or isinstance(distance, bool):
        raise FareError("Distance must be a number")
    try:
        value = float(distance)
    except (TypeError, ValueError):
        raise FareError("Distance must be a number") from None
    if math.isnan(value) or math.isinf(value) or value < 0:
        raise FareError(f"Distance must be a finite non-negative number, got {distance}")

    km = value / 1000.0
    km_rounded = round(km, 6)  # guard against floating-point noise before ceiling
    billed_km = math.ceil(km_rounded)
    rounded_up = billed_km > km_rounded

    amount: int
    if billed_km >= EXTENSION_THRESHOLD_KM:
        steps = (billed_km - EXTENSION_THRESHOLD_KM) // EXTENSION_STEP_KM + 1
        amount = EXTENSION_BASE_FARE + (steps - 1) * EXTENSION_STEP_FARE
    else:
        amount = FARE_TIERS[-1].fare_yuan
        for tier in FARE_TIERS:
            if tier.min_distance_km <= billed_km < tier.max_distance_km:
                amount = tier.fare_yuan
                break

    return Fare(amount_yuan=amount, distance_km=km, rounded_up=rounded_up)


def Sum_money(distance: float) -> int:
    """Return the fare in yuan for a distance given in meters."""
    return calculate_fare(distance).amount_yuan


AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MINUTES = 4.0


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate the travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line changes along the route.

    Returns:
        Estimated time in minutes, rounded to two decimals.

    Raises:
        FareError: If the inputs are invalid.
    """
    if distance < 0:
        raise FareError("Distance must be non-negative")
    if transfer_count < 0:
        raise FareError("Transfer count must be non-negative")
    travel_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = travel_minutes + transfer_count * TRANSFER_TIME_MINUTES
    return round(total, 2)
