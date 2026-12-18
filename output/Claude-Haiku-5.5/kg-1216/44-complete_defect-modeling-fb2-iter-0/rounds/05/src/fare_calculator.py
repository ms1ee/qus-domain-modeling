"""Beijing Subway fare and travel-time calculation.

Fare structure (distance in whole kilometers, fractional distances rounded up):
    0 - 6 km    : 3 yuan
    6 - 12 km   : 4 yuan
    12 - 22 km  : 5 yuan
    22 - 32 km  : 6 yuan
    > 32 km     : 6 yuan + 1 yuan for every started 20 km beyond 32 km
"""
import math
from dataclasses import dataclass

from errors import FareCalculationError, InvalidDistanceTypeError


@dataclass(frozen=True)
class FareTier:
    """A distance band of the progressive fare structure."""

    min_distance_km: float
    max_distance_km: float
    fare_yuan: int


@dataclass(frozen=True)
class Fare:
    """Result of a fare calculation."""

    amount_yuan: int
    distance_km: float


# Progressive tiers, ordered by distance (upper bounds inclusive, whole km).
FARE_TIERS = (
    FareTier(0.0, 6.0, 3),
    FareTier(6.0, 12.0, 4),
    FareTier(12.0, 22.0, 5),
    FareTier(22.0, 32.0, 6),
)
EXTENSION_START_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_STEP_FARE_YUAN = 1

# Average in-service speed used for time estimation, and time cost per transfer.
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MINUTES = 4.0


def _validate_distance(distance):
    """Validate a distance in meters and return it as a float.

    Raises:
        InvalidDistanceTypeError: If the distance is not a real number.
        FareCalculationError: If the distance is NaN, infinite or negative.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise InvalidDistanceTypeError("distance must be a number of meters")
    value = float(distance)
    if math.isnan(value) or math.isinf(value):
        raise FareCalculationError("distance must be a finite number")
    if value < 0:
        raise FareCalculationError("distance must not be negative")
    return value


def _rounded_up_km(meters):
    """Convert meters to whole kilometers, rounding fractional distances up."""
    return math.ceil(meters / 1000.0)


def Sum_money(distance) -> int:
    """Return the subway fare in yuan for a trip of ``distance`` meters.

    Args:
        distance: Travelled distance in meters.

    Returns:
        The fare as an integer number of yuan.

    Raises:
        FareCalculationError: If the distance is invalid.
    """
    meters = _validate_distance(distance)
    km = _rounded_up_km(meters)
    for tier in FARE_TIERS:
        if km <= tier.max_distance_km:
            return tier.fare_yuan
    base_fare = FARE_TIERS[-1].fare_yuan
    steps = math.ceil((km - EXTENSION_START_KM) / EXTENSION_STEP_KM)
    return base_fare + steps * EXTENSION_STEP_FARE_YUAN


def calculate_fare(distance) -> Fare:
    """Return a ``Fare`` object describing the fare for ``distance`` meters."""
    meters = _validate_distance(distance)
    return Fare(amount_yuan=Sum_money(meters), distance_km=meters / 1000.0)


def calculate_estimated_time(distance, transfer_count) -> float:
    """Estimate the travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line changes on the route.

    Returns:
        Estimated travel time in minutes (float).

    Raises:
        FareCalculationError: If the arguments are invalid.
    """
    meters = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise FareCalculationError("transfer count must be a non-negative integer")
    travel_minutes = (meters / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return travel_minutes + transfer_count * TRANSFER_TIME_MINUTES
