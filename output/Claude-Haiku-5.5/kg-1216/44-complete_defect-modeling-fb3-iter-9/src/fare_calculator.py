"""Beijing Subway fare calculation and estimated travel time."""

import math

from errors import FareCalculationError
from models import FareRule, Path

# Tiered fare structure (distances in kilometers, inclusive upper bounds).
FARE_RULES = (
    FareRule(min_distance_km=0.0, max_distance_km=6.0, fare_yuan=3),
    FareRule(min_distance_km=6.0, max_distance_km=12.0, fare_yuan=4),
    FareRule(min_distance_km=12.0, max_distance_km=22.0, fare_yuan=5),
    FareRule(min_distance_km=22.0, max_distance_km=32.0, fare_yuan=6),
)
# Beyond the last tier, 1 yuan is added for every started 20 km beyond 32 km.
EXTENSION_THRESHOLD_KM = FARE_RULES[-1].max_distance_km
EXTENSION_STEP_KM = 20.0
EXTENSION_STEP_FARE = 1

# Average operating speed used for time estimates, in km/h.
AVERAGE_SPEED_KMH = 35.0
# Average time spent per transfer, in minutes.
TRANSFER_TIME_MINUTES = 5.0


def _validate_distance_meters(distance):
    """Ensure ``distance`` is a finite, strictly positive number of meters.

    Raises:
        TypeError: if ``distance`` is not an int or float (bool is rejected too).
        ValueError: if ``distance`` is NaN, infinite, zero or negative.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if not math.isfinite(distance):
        raise ValueError("distance must be a finite number")
    if distance <= 0:
        raise ValueError("distance must be greater than zero")
    return distance


def _ceil_kilometers(meters):
    """Round a distance in meters up to whole kilometers, ignoring float noise."""
    # Rounding to 9 decimals removes binary floating-point residue such as
    # 6000.0000000001 m, which would otherwise be pushed into the next tier.
    return math.ceil(round(meters / 1000.0, 9))


def Sum_money(distance):
    """Return the fare in yuan for a trip of ``distance`` meters.

    The distance is rounded up to the next whole kilometer (ceiling rounding),
    then mapped to the tiered fare structure. Beyond 32 km, one extra yuan is
    charged for every started 20 km beyond 32 km.

    Raises:
        TypeError: if ``distance`` is not a number.
        ValueError: if ``distance`` is zero, negative or not finite.
    """
    meters = _validate_distance_meters(distance)
    km = _ceil_kilometers(meters)
    for rule in FARE_RULES:
        if km <= rule.max_distance_km:
            return rule.fare_yuan
    extra_steps = math.ceil((km - EXTENSION_THRESHOLD_KM) / EXTENSION_STEP_KM)
    return FARE_RULES[-1].fare_yuan + extra_steps * EXTENSION_STEP_FARE


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes for ``distance`` meters and ``transfer_count`` transfers."""
    meters = _validate_distance_meters(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    travel_minutes = (meters / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return round(travel_minutes + transfer_count * TRANSFER_TIME_MINUTES, 2)


class FareCalculator:
    """Object-oriented wrapper around the fare rules used by the query service.

    Attributes:
        rounding_mode: distance rounding strategy; only "ceil" is supported.
        rules: the tiered FareRule list in use.
    """

    SUPPORTED_ROUNDING = ("ceil",)

    def __init__(self, rounding_mode="ceil"):
        if rounding_mode not in self.SUPPORTED_ROUNDING:
            raise ValueError(f"unsupported rounding mode '{rounding_mode}'")
        self.rounding_mode = rounding_mode
        self.rules = FARE_RULES

    def calculate(self, distance_meters):
        """Return the fare in yuan for ``distance_meters``.

        Raises:
            FareCalculationError: if the distance is invalid.
        """
        try:
            return Sum_money(distance_meters)
        except (ValueError, TypeError) as exc:
            raise FareCalculationError(f"cannot calculate fare: {exc}") from exc

    def calculate_for_path(self, path):
        """Compute the fare of ``path``, store it in ``path.fare_yuan`` and return it."""
        path.fare_yuan = self.calculate(path.total_distance_meters)
        return path.fare_yuan
