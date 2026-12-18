"""Beijing Subway fare calculation and travel-time estimation.

Fare structure (distance rounded up to whole kilometers):
    0-6 km   : 3 yuan
    6-12 km  : 4 yuan
    12-22 km : 5 yuan
    22-32 km : 6 yuan
    >32 km   : 6 yuan, plus 1 yuan for every full 20 km travelled beyond 32 km
"""

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class FareRule:
    """A distance band and its fare.

    Attributes:
        min_distance_km: lower bound of the band (exclusive, except for the first band).
        max_distance_km: upper bound of the band (inclusive).
        fare_yuan: fare in yuan for the band.
    """

    min_distance_km: float
    max_distance_km: float
    fare_yuan: int


@dataclass(frozen=True)
class FareStructure:
    """A complete fare structure: ordered progressive rules plus extension step."""

    name: str
    rules: tuple
    extended_step_km: int


BEIJING_FARE_STRUCTURE = FareStructure(
    name="Beijing Subway Standard Fare",
    rules=(
        FareRule(0, 6, 3),
        FareRule(6, 12, 4),
        FareRule(12, 22, 5),
        FareRule(22, 32, 6),
    ),
    extended_step_km=20,
)

# Average operating speed of the subway including stops, in km/h.
AVERAGE_SPEED_KMH = 35.0
# Average time spent on each transfer, in minutes.
TRANSFER_TIME_MINUTES = 4.0


def distance_to_km_ceil(distance_m):
    """Convert a distance in meters to whole kilometers, rounding fractions up."""
    if isinstance(distance_m, bool) or not isinstance(distance_m, (int, float)):
        raise TypeError("distance must be a number of meters")
    if distance_m < 0:
        raise ValueError("distance must not be negative")
    return math.ceil(distance_m / 1000.0)


def fare_for_km(km, structure=BEIJING_FARE_STRUCTURE):
    """Return the fare in yuan for a whole-kilometer distance under ``structure``.

    Beyond the last progressive tier, the fare increases by one yuan for each
    complete extension step (20 km) travelled past the tier boundary.
    """
    for rule in structure.rules:
        if km <= rule.max_distance_km:
            return rule.fare_yuan
    last = structure.rules[-1]
    extra_km = km - last.max_distance_km
    increments = int(extra_km // structure.extended_step_km)
    return last.fare_yuan + increments


def Sum_money(distance):
    """Compute the subway fare in yuan for a travel distance given in meters."""
    km = distance_to_km_ceil(distance)
    return fare_for_km(km)


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes for a distance in meters and a number of transfers."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if distance < 0:
        raise ValueError("distance must not be negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    travel_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    transfer_minutes = transfer_count * TRANSFER_TIME_MINUTES
    return round(travel_minutes + transfer_minutes, 1)
