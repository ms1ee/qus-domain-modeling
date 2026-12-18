"""Beijing Subway fare calculation and travel-time estimation.

Fare structure:
    0-6 km    : 3 yuan
    6-12 km   : 4 yuan
    12-22 km  : 5 yuan
    22-32 km  : 6 yuan
    >32 km    : 6 yuan + 1 yuan for every further (or partial) 20 km

Distances are rounded up to the next whole kilometre before the tier is
determined, so any fractional distance belongs to the higher tier.
"""

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class FareRule:
    """A distance band and the fare charged for it."""

    min_distance_km: float
    max_distance_km: float
    fare: int


FARE_RULES = (
    FareRule(0.0, 6.0, 3),
    FareRule(6.0, 12.0, 4),
    FareRule(12.0, 22.0, 5),
    FareRule(22.0, 32.0, 6),
)

EXTENSION_BASE_KM = 32.0
EXTENSION_STEP_KM = 20.0
EXTENSION_STEP_FARE = 1

AVERAGE_SPEED_KMH = 35.0
BASE_BOARDING_MINUTES = 3.0
MINUTES_PER_TRANSFER = 5.0

_EPSILON = 1e-9


def _validate_distance(distance):
    """Ensure a distance in meters is a finite, non-negative number."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be finite")
    if distance < 0:
        raise ValueError("distance must be non-negative")


def _ceil_km(distance_m):
    """Round a distance in meters up to whole kilometres."""
    return max(0, math.ceil(distance_m / 1000.0 - _EPSILON))


def Sum_money(distance):
    """Calculate the subway fare for a travel distance.

    Args:
        distance: Travel distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If distance is not numeric.
        ValueError: If distance is negative or not finite.
    """
    _validate_distance(distance)
    km = _ceil_km(distance)
    for rule in FARE_RULES:
        if km <= rule.max_distance_km:
            return rule.fare
    extra_km = km - EXTENSION_BASE_KM
    steps = math.ceil(extra_km / EXTENSION_STEP_KM)
    return FARE_RULES[-1].fare + steps * EXTENSION_STEP_FARE


class FareCalculator:
    """Object wrapper around ``Sum_money`` with a configurable rounding policy."""

    SUPPORTED_POLICIES = ("ceil",)

    def __init__(self, rounding_policy="ceil"):
        if rounding_policy not in self.SUPPORTED_POLICIES:
            raise ValueError(f"Unsupported rounding policy '{rounding_policy}'")
        self.rounding_policy = rounding_policy

    def calculate(self, distance):
        """Return the fare in yuan for ``distance`` meters."""
        return Sum_money(distance)


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of line changes.

    Returns:
        float: Estimated minutes, rounded to two decimals.

    Raises:
        ValueError: If inputs are negative or invalid.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    travel = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = BASE_BOARDING_MINUTES + travel + transfer_count * MINUTES_PER_TRANSFER
    return round(float(total), 2)
