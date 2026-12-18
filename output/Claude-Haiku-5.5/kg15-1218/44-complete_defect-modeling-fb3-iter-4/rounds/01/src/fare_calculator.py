"""Beijing Subway fare calculation and travel time estimation.

Fare structure:
  * 0-6 km: 3 yuan
  * 6-12 km: 4 yuan
  * 12-22 km: 5 yuan
  * 22-32 km: 6 yuan
  * Over 32 km: +1 yuan for every full 20 km travelled beyond 32 km

Distances are rounded up to whole kilometres before the tier lookup, so any
fractional distance is charged at the next kilometre boundary.
"""

import math

from models import FareTier

FARE_TIERS = (
    FareTier(min_distance_km=0.0, max_distance_km=6.0, fare_yuan=3),
    FareTier(min_distance_km=6.0, max_distance_km=12.0, fare_yuan=4),
    FareTier(min_distance_km=12.0, max_distance_km=22.0, fare_yuan=5),
    FareTier(min_distance_km=22.0, max_distance_km=32.0, fare_yuan=6),
)
BASE_MAX_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_STEP_FARE = 1

AVERAGE_SPEED_KMH = 35.0        # average operating speed including stops
TRANSFER_TIME_MINUTES = 4.0     # average walking/waiting time per transfer


def get_fare_tiers():
    """Return the fare tiers as a list (ordered by distance)."""
    return list(FARE_TIERS)


def ceil_distance_km(distance_meters):
    """Convert meters to whole kilometres, rounding fractional parts upward.

    Raises:
        ValueError: If the distance is negative or not a finite number.
    """
    if isinstance(distance_meters, bool) or not isinstance(distance_meters, (int, float)):
        raise ValueError("distance must be a number of meters")
    if math.isnan(distance_meters) or math.isinf(distance_meters):
        raise ValueError("distance must be finite")
    if distance_meters < 0:
        raise ValueError("distance must not be negative")
    km = round(distance_meters / 1000.0, 6)  # guard against float noise
    return math.ceil(km)


def Sum_money(distance):
    """Compute the subway fare for a travelled distance.

    Args:
        distance: Travelled distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        ValueError: If the distance is invalid.
    """
    km = ceil_distance_km(distance)
    for tier in FARE_TIERS:
        if km <= tier.max_distance_km:
            return tier.fare_yuan
    # Beyond 32 km: one extra yuan for each complete 20 km travelled past 32 km.
    extra_km = km - BASE_MAX_KM
    steps = extra_km // EXTENSION_STEP_KM
    return FARE_TIERS[-1].fare_yuan + steps * EXTENSION_STEP_FARE


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        float: Estimated time in minutes, rounded to one decimal place.

    Raises:
        ValueError: If the distance or transfer count is negative.
    """
    if distance < 0:
        raise ValueError("distance must not be negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    riding_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = riding_minutes + transfer_count * TRANSFER_TIME_MINUTES
    return round(total, 1)
