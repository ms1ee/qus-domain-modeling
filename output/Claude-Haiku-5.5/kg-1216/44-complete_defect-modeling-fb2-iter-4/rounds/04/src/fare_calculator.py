"""Fare and travel time calculation based on the Beijing Subway fare structure.

Fare structure (distance in meters):
    0-6 km      -> 3 yuan   (fractional kilometers are rounded up for tier lookup)
    6-12 km     -> 4 yuan
    12-22 km    -> 5 yuan
    22-32 km    -> 6 yuan
    over 32 km  -> 6 yuan + 1 yuan for every complete 20 km beyond 32 km
"""

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class FareRule:
    """A distance band of the fare structure.

    Attributes:
        min_distance_km: lower bound (exclusive) of the band in kilometers.
        max_distance_km: upper bound (inclusive) of the band in kilometers.
        fare_yuan: fare charged within the band.
        increment_per_20km_yuan: additional yuan per complete 20 km beyond the band
            (used by the extension rule only).
    """

    min_distance_km: float
    max_distance_km: float
    fare_yuan: int
    increment_per_20km_yuan: int = 0


# Progressive tiers, ordered by distance.
BASE_FARE_RULES = (
    FareRule(0.0, 6.0, 3),
    FareRule(6.0, 12.0, 4),
    FareRule(12.0, 22.0, 5),
    FareRule(22.0, 32.0, 6),
)

# Extension rule applied to distances above the last base tier.
EXTENSION_RULE = FareRule(32.0, float("inf"), BASE_FARE_RULES[-1].fare_yuan, 1)
EXTENSION_STEP_METERS = 20000.0

# Parameters for the estimated travel time.
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MINUTES = 5.0


@dataclass(frozen=True)
class Fare:
    """Result of a fare calculation.

    Attributes:
        amount_yuan: fare in yuan.
        chargeable_distance_km: distance used for charging, rounded up to whole kilometers.
    """

    amount_yuan: int
    chargeable_distance_km: float


def _validate_distance(distance):
    """Convert a distance in meters to float, rejecting invalid values."""
    try:
        value = float(distance)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid distance: {distance!r}") from exc
    if math.isnan(value) or math.isinf(value):
        raise ValueError("Distance must be a finite number")
    if value < 0:
        raise ValueError("Distance must be non-negative")
    return value


def chargeable_distance_km(distance):
    """Convert a distance in meters to chargeable kilometers, rounding fractions up.

    Args:
        distance: distance in meters.

    Returns:
        float: the chargeable distance in whole kilometers.
    """
    meters = _validate_distance(distance)
    # round() guards against floating point noise such as 6.000000000001 km.
    return float(math.ceil(round(meters / 1000.0, 6)))


def Sum_money(distance):
    """Calculate the subway fare for a distance.

    Args:
        distance: distance in meters.

    Returns:
        int: fare in yuan.

    Raises:
        ValueError: if the distance is invalid.
    """
    meters = _validate_distance(distance)
    km = chargeable_distance_km(meters)
    for rule in BASE_FARE_RULES:
        if km <= rule.max_distance_km:
            return rule.fare_yuan
    # Each complete 20 km beyond 32 km adds 1 yuan, measured on the exact distance.
    extra_meters = meters - EXTENSION_RULE.min_distance_km * 1000.0
    extra_blocks = int(math.floor(round(extra_meters / EXTENSION_STEP_METERS, 9)))
    return EXTENSION_RULE.fare_yuan + extra_blocks * EXTENSION_RULE.increment_per_20km_yuan


def calculate_fare(distance):
    """Return a Fare object describing the fare for a distance in meters."""
    km = chargeable_distance_km(distance)
    return Fare(amount_yuan=Sum_money(distance), chargeable_distance_km=km)


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: distance in meters.
        transfer_count: number of line transfers.

    Returns:
        float: estimated travel time in minutes.
    """
    meters = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    riding_minutes = (meters / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return riding_minutes + transfer_count * TRANSFER_TIME_MINUTES
