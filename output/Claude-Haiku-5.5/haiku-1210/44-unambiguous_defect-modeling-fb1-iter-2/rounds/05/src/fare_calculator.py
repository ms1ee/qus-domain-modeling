"""Beijing Subway fare calculation and travel time estimation."""

import math
from dataclasses import dataclass
from typing import Optional

EXTENDED_STEP_M = 20000  # extended tier: +1 yuan for every 20 km beyond 32 km


@dataclass(frozen=True)
class FareTier:
    """One distance band of the fare structure.

    Attributes:
        min_distance: lower bound in meters (inclusive).
        max_distance: upper bound in meters (exclusive), None for the open-ended tier.
        fare: fare in yuan at the start of the band.
        increment_per_km: fare increase per kilometer inside the band (0 for flat bands).
    """
    min_distance: float
    max_distance: Optional[float]
    fare: int
    increment_per_km: float


FARE_TIERS = (
    FareTier(0, 6000, 3, 0.0),        # basic: 0-6 km, 3 yuan
    FareTier(6000, 12000, 4, 0.0),    # progressive: 6-12 km, 4 yuan
    FareTier(12000, 22000, 5, 0.0),   # progressive: 12-22 km, 5 yuan
    FareTier(22000, 32000, 6, 0.0),   # progressive: 22-32 km, 6 yuan
    FareTier(32000, None, 7, 1.0 / 20.0),  # extended: 32 km+, 7 yuan, +1 per 20 km
)

# Average operating speed used for travel time estimates (km/h).
AVERAGE_SPEED_KMH = 35.0
# Fixed time for entering and boarding the first train (minutes).
BOARDING_MINUTES = 3.0
# Average time lost per transfer (minutes).
TRANSFER_MINUTES = 5.0


def _validate_distance(distance):
    """Return the distance as a float; reject non-numeric, NaN, infinite or negative values."""
    try:
        value = float(distance)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"distance must be a number, got {distance!r}") from exc
    if math.isnan(value) or math.isinf(value):
        raise ValueError(f"distance must be finite, got {distance!r}")
    if value < 0:
        raise ValueError(f"distance must not be negative, got {distance!r}")
    return value


def Sum_money(distance):
    """Calculate the subway fare in yuan for a travel distance.

    Boundary handling (the raw distance in meters is compared with the thresholds):
        distance < 6000 m                -> 3 yuan
        6000 m  <= distance < 12000 m    -> 4 yuan
        12000 m <= distance < 22000 m    -> 5 yuan
        22000 m <= distance < 32000 m    -> 6 yuan
        distance >= 32000 m              -> 7 yuan, plus 1 yuan per further 20 km

    Args:
        distance: travel distance in meters.

    Returns:
        int: fare in yuan.
    """
    meters = _validate_distance(distance)
    for tier in FARE_TIERS[:-1]:
        if meters < tier.max_distance:
            return tier.fare
    extended = FARE_TIERS[-1]
    return extended.fare + int((meters - extended.min_distance) // EXTENDED_STEP_M)


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    A route with no travel (zero distance and no transfers) takes 0 minutes.
    Otherwise the estimate is boarding time + in-vehicle time + transfer time.

    Args:
        distance: travel distance in meters.
        transfer_count: number of transfers on the route.

    Returns:
        float: estimated minutes.
    """
    try:
        meters = float(distance)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"distance must be a number, got {distance!r}") from exc
    if math.isnan(meters) or math.isinf(meters) or meters < 0:
        raise ValueError("distance must be a finite, non-negative number")
    transfers = int(transfer_count)
    if transfers < 0:
        raise ValueError("transfer_count must not be negative")
    if meters == 0 and transfers == 0:
        return 0.0
    in_vehicle = (meters / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return BOARDING_MINUTES + in_vehicle + TRANSFER_MINUTES * transfers
