"""Beijing Subway fare calculation.

Fare structure (distances in metres; fractional distances are rounded up):
    0-6 km    : 3 yuan   (6 km included)
    6-12 km   : 4 yuan   (12 km included)
    12-22 km  : 5 yuan   (22 km included)
    22-32 km  : 6 yuan   (32 km included)
    > 32 km   : 6 yuan + 1 yuan for every further 20 km (a partial 20 km counts as a full step)

All boundary comparisons are performed directly on metres to avoid
floating-point errors introduced by converting to kilometres.
"""
import math
from dataclasses import dataclass

TIER_BOUNDARY_METERS = (6000, 12000, 22000, 32000)
TIER_FARES_YUAN = (3, 4, 5, 6)

EXTENSION_START_METERS = 32000
EXTENSION_STEP_METERS = 20000
EXTENSION_STEP_YUAN = 1

AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MINUTES = 4.0


@dataclass(frozen=True)
class FareRule:
    """A fare tier covering distances up to ``max_km`` (inclusive)."""

    min_km: float
    max_km: float
    fare_yuan: int
    increment_per_km: float = 0.0  # yuan per km beyond the tier start (0 for flat tiers)


TIER_RULES = (
    FareRule(0.0, 6.0, 3),
    FareRule(6.0, 12.0, 4),
    FareRule(12.0, 22.0, 5),
    FareRule(22.0, 32.0, 6),
)
EXTENSION_RULE = FareRule(32.0, math.inf, 6,
                          EXTENSION_STEP_YUAN / (EXTENSION_STEP_METERS / 1000.0))


def _validate_distance(distance):
    """Validate a distance in metres and return it as a number."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of metres")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must not be negative")
    return distance


def Sum_money(distance):
    """Return the fare in yuan for a trip of ``distance`` metres.

    Fractional metres beyond a boundary push the trip into the next band,
    i.e. the distance is rounded up to the next whole metre-threshold check
    performed with exact comparisons.

    Raises:
        TypeError: if distance is not a number.
        ValueError: if distance is negative or not finite.
    """
    meters = _validate_distance(distance)
    for boundary, fare in zip(TIER_BOUNDARY_METERS, TIER_FARES_YUAN):
        if meters <= boundary:
            return fare
    extra = meters - EXTENSION_START_METERS
    steps = math.ceil(extra / EXTENSION_STEP_METERS)
    return EXTENSION_RULE.fare_yuan + steps * EXTENSION_STEP_YUAN


class FareCalculator:
    """Object-oriented wrapper around the fare structure."""

    def __init__(self, round_up_fractional_km=True):
        self.round_up_fractional_km = round_up_fractional_km

    def calculate(self, distance):
        """Return the fare in yuan for ``distance`` metres."""
        meters = _validate_distance(distance)
        if not self.round_up_fractional_km:
            meters = math.floor(meters / 1000.0) * 1000
        return Sum_money(meters)


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes for ``distance`` metres and transfers."""
    meters = _validate_distance(distance)
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    riding_minutes = meters / 1000.0 / AVERAGE_SPEED_KMH * 60.0
    return round(riding_minutes + transfer_count * TRANSFER_TIME_MINUTES, 2)
