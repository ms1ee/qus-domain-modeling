"""Beijing Subway fare calculation and travel time estimation.

Fare structure (distance in kilometers):
    0 km (no travel) : 0 yuan
    0 - 6 km    : 3 yuan
    6 - 12 km   : 4 yuan
    12 - 22 km  : 5 yuan
    22 - 32 km  : 6 yuan
    > 32 km     : 6 yuan + 1 yuan for every further 20 km (or part thereof)

Fractional distances are rounded up to whole kilometers before tier lookup
when ``round_up`` is enabled (the default). Kilometer values are first
normalized to a fixed precision so that floating-point noise at exact
boundaries (e.g. 6000.0000000001 m) does not push a trip into the next tier.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

METERS_PER_KM = 1000.0
KM_PRECISION_DIGITS = 6
EXTENSION_START_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_BASE_FARE = 6
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MINUTES = 5.0


@dataclass(frozen=True)
class FareRule:
    """A distance band and its flat fare.

    Attributes:
        min_km: Lower bound of the band (exclusive, except for the first band).
        max_km: Upper bound of the band (inclusive).
        fare_yuan: Fare charged for the band.
    """

    min_km: float
    max_km: float
    fare_yuan: int


FARE_RULES: tuple = (
    FareRule(0, 6, 3),
    FareRule(6, 12, 4),
    FareRule(12, 22, 5),
    FareRule(22, 32, 6),
)


def _validate_distance(distance) -> float:
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be finite")
    if distance < 0:
        raise ValueError("distance must be non-negative")
    return float(distance)


def _normalize_km(meters: float, round_up: bool) -> float:
    """Convert meters to kilometers, removing float noise and optionally rounding up."""
    km = round(meters / METERS_PER_KM, KM_PRECISION_DIGITS)
    if round_up:
        km = float(math.ceil(km))
    return km


def _fare_for_km(km: float) -> int:
    """Map a distance in kilometers to a fare in yuan."""
    if km <= 0:
        return 0
    for rule in FARE_RULES:
        if km <= rule.max_km:
            return rule.fare_yuan
    # Each full 20 km beyond 32 km adds 1 yuan.
    extra_steps = math.floor(round((km - EXTENSION_START_KM) / EXTENSION_STEP_KM,
                                   KM_PRECISION_DIGITS))
    return EXTENSION_BASE_FARE + extra_steps


def Sum_money(distance) -> int:
    """Calculate the subway fare for a trip.

    Args:
        distance: Travel distance in meters.

    Returns:
        Fare in whole yuan.

    Raises:
        ValueError: If ``distance`` is not a finite non-negative number.
    """
    meters = _validate_distance(distance)
    return _fare_for_km(_normalize_km(meters, round_up=True))


class FareCalculator:
    """Object-oriented wrapper around the fare rules.

    Attributes:
        round_up_fractional_distance: If True, fractional kilometers are
            rounded up before determining the fare tier.
    """

    def __init__(self, round_up_fractional_distance: bool = True):
        self.round_up_fractional_distance = round_up_fractional_distance

    def calculate(self, distance) -> int:
        """Return the fare in yuan for ``distance`` meters."""
        meters = _validate_distance(distance)
        return _fare_for_km(_normalize_km(meters, self.round_up_fractional_distance))


def calculate_estimated_time(distance, transfer_count) -> float:
    """Estimate travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of line transfers.

    Returns:
        Estimated time in minutes, rounded to two decimals.
    """
    meters = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise ValueError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    travel_minutes = (meters / METERS_PER_KM) / AVERAGE_SPEED_KMH * 60.0
    total = travel_minutes + transfer_count * TRANSFER_TIME_MINUTES
    return round(total, 2)
