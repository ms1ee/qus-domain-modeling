"""Fare and travel-time calculation based on the Beijing Subway fare structure."""

from __future__ import annotations

import math
from dataclasses import dataclass

METERS_PER_KM = 1000.0
AVERAGE_SPEED_KMH = 35.0          # average operating speed used for time estimates
TRANSFER_TIME_MINUTES = 5.0       # extra time allowed per line change

# Tolerance used when rounding kilometers up, so floating-point noise at an exact
# boundary (e.g. 6000.0000000001 m) does not move the fare into the next tier.
_CEIL_EPSILON_KM = 1e-9


class DistanceError(ValueError, TypeError):
    """Raised for distances that are missing, non-numeric, non-finite or negative."""


@dataclass(frozen=True)
class FareRule:
    """Fare for a distance band. Distances are in kilometers and the band upper bound is inclusive."""

    min_distance_km: float
    max_distance_km: float | None
    fare_yuan: int


# Basic fare tiers: 0-6 km: 3 yuan, 6-12 km: 4 yuan, 12-22 km: 5 yuan, 22-32 km: 6 yuan.
FARE_RULES: tuple[FareRule, ...] = (
    FareRule(0.0, 6.0, 3),
    FareRule(6.0, 12.0, 4),
    FareRule(12.0, 22.0, 5),
    FareRule(22.0, 32.0, 6),
)

# Extended fare: beyond 32 km, +1 yuan for every further 20 km (or part thereof).
EXTENSION_START_KM = 32.0
EXTENSION_STEP_KM = 20.0
EXTENSION_STEP_YUAN = 1


def _validate_distance(distance) -> float:
    """Validate a distance in meters and return it as a float.

    Raises:
        DistanceError: if the value is missing, boolean, non-numeric,
            non-finite or negative.
    """
    if distance is None or isinstance(distance, bool):
        raise DistanceError("distance must be a number of meters")
    try:
        value = float(distance)
    except (TypeError, ValueError) as exc:
        raise DistanceError("distance must be a number of meters") from exc
    if not math.isfinite(value):
        raise DistanceError("distance must be a finite number")
    if value < 0:
        raise DistanceError("distance must be non-negative")
    return value


def _ceil_km(meters: float) -> int:
    """Convert meters to whole kilometers, rounding fractional kilometers up."""
    return math.ceil(meters / METERS_PER_KM - _CEIL_EPSILON_KM)


def Sum_money(distance: float) -> int:
    """Return the fare in yuan for a travel distance given in meters.

    Fractional kilometers are rounded up (ceiling), so 6.2 km is charged as 7 km.
    Distances up to 32 km follow the basic tiers; beyond 32 km the fare rises by
    1 yuan for every 20 km (or part thereof).

    Raises:
        DistanceError: for invalid distance values (also a ValueError and TypeError).
    """
    meters = _validate_distance(distance)
    km = _ceil_km(meters)
    for rule in FARE_RULES:
        if rule.max_distance_km is not None and km <= rule.max_distance_km:
            return rule.fare_yuan
    base_fare = FARE_RULES[-1].fare_yuan
    extra_steps = math.ceil((km - EXTENSION_START_KM) / EXTENSION_STEP_KM)
    return base_fare + extra_steps * EXTENSION_STEP_YUAN


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate travel time in minutes for a distance in meters and a number of transfers."""
    meters = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    travel_minutes = (meters / METERS_PER_KM) / AVERAGE_SPEED_KMH * 60.0
    return round(travel_minutes + transfer_count * TRANSFER_TIME_MINUTES, 2)
