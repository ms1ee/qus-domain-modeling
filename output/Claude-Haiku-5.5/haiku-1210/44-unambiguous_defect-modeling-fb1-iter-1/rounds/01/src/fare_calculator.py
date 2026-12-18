"""Beijing Subway fare calculation based on travelled distance."""
import math
from dataclasses import dataclass
from typing import Optional

CURRENCY = "yuan"
EXTENDED_STEP_KM = 20.0  # one extra yuan for every (started) 20 km beyond 32 km


class FareError(ValueError):
    """Raised when a fare cannot be calculated from the given input."""


@dataclass(frozen=True)
class FareTier:
    """A distance band of the fare structure.

    Attributes:
        name: human readable tier name.
        minDistanceMeters: inclusive lower bound of the band.
        maxDistanceMeters: exclusive upper bound, or None for an open band.
        baseFare: fare (yuan) at the lower bound of the band.
        incrementPerKm: extra yuan per kilometer beyond the lower bound.
    """

    name: str
    minDistanceMeters: float
    maxDistanceMeters: Optional[float]
    baseFare: int
    incrementPerKm: float


FARE_TIERS = (
    FareTier("Basic", 0.0, 6000.0, 3, 0.0),
    FareTier("Progressive 6-12 km", 6000.0, 12000.0, 4, 0.0),
    FareTier("Progressive 12-22 km", 12000.0, 22000.0, 5, 0.0),
    FareTier("Progressive 22-32 km", 22000.0, 32000.0, 6, 0.0),
    FareTier("Extended over 32 km", 32000.0, None, 7, 1.0 / EXTENDED_STEP_KM),
)


def _normalize_distance(distance):
    """Validate a distance in meters and round fractional values up."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise FareError("Distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise FareError("Distance must be a finite number")
    if distance < 0:
        raise FareError("Distance must not be negative")
    return math.ceil(distance)


def find_tier(meters):
    """Return the fare tier that a distance (integer meters) falls into.

    Boundary values belong to the upper tier: 6000 m enters the 6-12 km tier.
    """
    for tier in FARE_TIERS:
        if meters >= tier.minDistanceMeters and (
            tier.maxDistanceMeters is None or meters < tier.maxDistanceMeters
        ):
            return tier
    return FARE_TIERS[-1]


def Sum_money(distance):
    """Return the fare in yuan for a travelled distance in meters.

    Args:
        distance: travelled distance in meters; fractional values are rounded up.

    Returns:
        int fare amount in yuan.

    Raises:
        FareError: if the distance is invalid.
    """
    meters = _normalize_distance(distance)
    tier = find_tier(meters)
    extra_km = (meters - tier.minDistanceMeters) / 1000.0
    # round() removes floating point noise before rounding the step count up,
    # so every started 20 km beyond 32 km adds one yuan.
    steps = math.ceil(round(extra_km * tier.incrementPerKm, 9))
    return int(tier.baseFare + steps)


AVERAGE_SPEED_KMH = 35.0      # average in-train speed including stops
BOARDING_OVERHEAD_MIN = 3.0   # time to enter and reach the platform
TRANSFER_TIME_MIN = 5.0       # walking and waiting per transfer


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: travelled distance in meters.
        transfer_count: number of transfers on the route.

    Returns:
        float estimated travel time in minutes, rounded to two decimals.

    Raises:
        FareError: if inputs are invalid.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance < 0:
        raise FareError("Distance must be a non-negative number of meters")
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise FareError("Transfer count must be a non-negative integer")
    in_train = distance / 1000.0 / AVERAGE_SPEED_KMH * 60.0
    total = BOARDING_OVERHEAD_MIN + in_train + transfer_count * TRANSFER_TIME_MIN
    return round(float(total), 2)
