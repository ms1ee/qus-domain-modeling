"""Beijing Subway fare calculation and travel time estimation.

Fare structure (distances in meters, each tier starts at its lower bound):
  * [0, 6 km): 3 yuan
  * [6 km, 12 km): 4 yuan
  * [12 km, 22 km): 5 yuan
  * [22 km, 32 km): 6 yuan
  * 32 km and beyond: 7 yuan, plus 1 yuan for every further full 20 km

Fractional distances are handled by comparing the exact distance in meters,
so any distance inside a band is charged the band's fare.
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
EXTENSION_START_FARE = 7

AVERAGE_SPEED_KMH = 35.0        # average operating speed including stops
TRANSFER_TIME_MINUTES = 4.0     # average walking/waiting time per transfer


def get_fare_tiers():
    """Return the fare tiers as a list (ordered by distance)."""
    return list(FARE_TIERS)


def _validate_meters(distance_meters):
    """Validate a distance in meters and return it as a float.

    Raises:
        ValueError: If the distance is not a finite, non-negative number.
    """
    if isinstance(distance_meters, bool) or not isinstance(distance_meters, (int, float)):
        raise ValueError("distance must be a number of meters")
    if math.isnan(distance_meters) or math.isinf(distance_meters):
        raise ValueError("distance must be finite")
    if distance_meters < 0:
        raise ValueError("distance must not be negative")
    return float(distance_meters)


def ceil_distance_km(distance_meters):
    """Convert meters to whole kilometres, rounding fractional parts upward.

    Raises:
        ValueError: If the distance is negative or not a finite number.
    """
    meters = _validate_meters(distance_meters)
    km = round(meters / 1000.0, 6)  # guard against float noise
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
    meters = _validate_meters(distance)
    for tier in FARE_TIERS:
        if meters < tier.max_distance_km * 1000.0:
            return tier.fare_yuan
    # 32 km and beyond: 7 yuan, plus 1 yuan for every further full 20 km.
    extra_km = (meters - BASE_MAX_KM * 1000.0) / 1000.0
    steps = math.floor(extra_km / EXTENSION_STEP_KM)
    return EXTENSION_START_FARE + steps * EXTENSION_STEP_FARE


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
