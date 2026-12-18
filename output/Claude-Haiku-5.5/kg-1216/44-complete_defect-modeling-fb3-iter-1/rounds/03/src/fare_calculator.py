"""Beijing Subway fare calculation based on the distance fare structure."""

import math
from dataclasses import dataclass

# Distance step (km) and surcharge (yuan) applied from the end of the last tier onwards.
EXTENSION_STEP_KM = 20
EXTENSION_STEP_YUAN = 1

# Average operating speed (km/h) and extra time per transfer (minutes).
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MIN = 3.0


@dataclass(frozen=True)
class FareTier:
    """A distance band [min_distance_km, max_distance_km) and the fare (yuan) charged for it."""

    min_distance_km: float
    max_distance_km: float
    fare_yuan: int


FARE_TIERS = (
    FareTier(0.0, 6.0, 3),
    FareTier(6.0, 12.0, 4),
    FareTier(12.0, 22.0, 5),
    FareTier(22.0, 32.0, 6),
)


def get_fare_tiers():
    """Return the fare tiers as a list (ordered by distance)."""
    return list(FARE_TIERS)


def ceil_km(distance_m):
    """Convert meters to whole kilometers, rounding fractional kilometers up."""
    return math.ceil(round(distance_m / 1000.0, 9))


def _parse_meters(distance):
    """Validate and convert a distance in meters to float."""
    if isinstance(distance, bool):
        raise ValueError("distance must be a number of meters")
    try:
        meters = float(distance)
    except (TypeError, ValueError) as exc:
        raise ValueError("distance must be a number of meters") from exc
    if math.isnan(meters) or meters < 0:
        raise ValueError("distance must be a non-negative number of meters")
    return meters


def Sum_money(distance):
    """Return the fare in yuan for a travel distance given in meters.

    Distance bands (lower bound inclusive, upper bound exclusive, in km):
      [0, 6) -> 3 yuan
      [6, 12) -> 4 yuan
      [12, 22) -> 5 yuan
      [22, 32) -> 6 yuan
    From 32 km onwards the fare is 7 yuan, and it rises by 1 yuan at every further
    20 km step: [32, 52) -> 7, [52, 72) -> 8, [72, 92) -> 9, ...
    """
    meters = _parse_meters(distance)
    km = meters / 1000.0

    for tier in FARE_TIERS:
        if km < tier.max_distance_km:
            return tier.fare_yuan

    last_tier = FARE_TIERS[-1]
    # Steps counted from the end of the last tier; the first surcharge applies at 32 km.
    steps_beyond = math.floor(round((km - last_tier.max_distance_km) / EXTENSION_STEP_KM, 9))
    return last_tier.fare_yuan + (steps_beyond + 1) * EXTENSION_STEP_YUAN


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes for a distance (meters) and transfer count."""
    meters = _parse_meters(distance)
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    travel_min = (meters / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return travel_min + transfer_count * TRANSFER_TIME_MIN


def format_fare(amount_yuan):
    """Format a fare amount as 'Fare: X yuan'."""
    return f"Fare: {amount_yuan} yuan"
