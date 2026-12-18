"""Beijing Subway fare calculation.

Fare structure (distance in metres, rounded up to whole kilometres first):
    0-6 km    : 3 yuan   (up to and including 6 km)
    6-12 km   : 4 yuan   (up to and including 12 km)
    12-22 km  : 5 yuan   (up to and including 22 km)
    22-32 km  : 6 yuan   (up to and including 32 km)
    > 32 km   : 6 yuan + 1 yuan for every 20 km (or part) beyond 32 km,
                each full 20 km crossing adds one more yuan

Fractional kilometres are rounded up (ceiling) before the band is chosen.
"""
import math
from dataclasses import dataclass

TIER_UPPER_KM = (6, 12, 22, 32)
TIER_FARES_YUAN = (3, 4, 5, 6)

EXTENSION_START_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_STEP_YUAN = 1

AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MINUTES = 4.0


@dataclass(frozen=True)
class FareRule:
    """A fare band covering billable kilometres in (min_km, max_km]."""

    min_km: float
    max_km: float
    fare_yuan: int


TIER_RULES = (
    FareRule(0, 6, 3),
    FareRule(6, 12, 4),
    FareRule(12, 22, 5),
    FareRule(22, 32, 6),
)


def _validate_distance(distance):
    """Validate a distance in metres and return it as a number."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of metres")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must not be negative")
    return distance


def _billable_km(distance):
    """Round the distance in metres up to whole kilometres."""
    return math.ceil(_validate_distance(distance) / 1000.0)


def Sum_money(distance):
    """Return the fare in yuan for a trip of ``distance`` metres.

    Raises:
        TypeError: if distance is not a number.
        ValueError: if distance is negative or not finite.
    """
    km = _billable_km(distance)
    for upper, fare in zip(TIER_UPPER_KM, TIER_FARES_YUAN):
        if km <= upper:
            return fare
    extra_km = km - EXTENSION_START_KM
    steps = (extra_km // EXTENSION_STEP_KM) + 1
    return TIER_FARES_YUAN[-1] + steps * EXTENSION_STEP_YUAN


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
