"""Fare calculation and travel time estimation for the Beijing Subway."""

import math
from dataclasses import dataclass
from typing import Tuple


@dataclass(frozen=True)
class FareTier:
    """A distance band (in kilometers, upper bound inclusive) and its fare."""

    min_distance_km: float
    max_distance_km: float
    price_yuan: int


# Progressive fare tiers. Distances are rounded up to whole kilometers before lookup.
FARE_TIERS: Tuple[FareTier, ...] = (
    FareTier(0.0, 6.0, 3),
    FareTier(6.0, 12.0, 4),
    FareTier(12.0, 22.0, 5),
    FareTier(22.0, 32.0, 6),
)

# Extension beyond the last tier: +1 yuan for every 20 kilometers (or part thereof).
EXTENSION_INTERVAL_KM = 20
EXTENSION_PRICE_YUAN = 1

# Average operating speed (km/h) and time penalties used for travel time estimates.
AVERAGE_SPEED_KMH = 35.0
BOARDING_TIME_MIN = 2.0
TRANSFER_TIME_MIN = 4.0


def _validate_distance(distance) -> float:
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must be non-negative")
    return float(distance)


def Sum_money(distance: float) -> int:
    """Return the fare in yuan for a trip of ``distance`` meters.

    The distance is rounded up to whole kilometers (ceiling rounding), so any
    fractional part moves the trip into the next kilometer band. For example,
    6.0 km costs 3 yuan while 6.1 km costs 4 yuan.

    Args:
        distance: Travelled distance in meters.

    Returns:
        Fare in yuan (integer).
    """
    meters = _validate_distance(distance)
    km_ceil = math.ceil(meters / 1000.0)

    for tier in FARE_TIERS:
        if km_ceil <= tier.max_distance_km:
            return tier.price_yuan

    base_limit = FARE_TIERS[-1].max_distance_km
    base_price = FARE_TIERS[-1].price_yuan
    extra_km = km_ceil - base_limit
    steps = math.ceil(extra_km / EXTENSION_INTERVAL_KM)
    return base_price + steps * EXTENSION_PRICE_YUAN


class FareCalculator:
    """Object-oriented wrapper around the fare rules."""

    rounding_policy = "ceiling_km"

    def calculate(self, distance: float) -> int:
        """Return the fare in yuan for ``distance`` meters."""
        return Sum_money(distance)


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate the travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line transfers on the route.

    Returns:
        Estimated travel time in minutes (float).
    """
    meters = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    if meters == 0:
        return 0.0
    travel_min = (meters / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return float(BOARDING_TIME_MIN + travel_min + transfer_count * TRANSFER_TIME_MIN)
