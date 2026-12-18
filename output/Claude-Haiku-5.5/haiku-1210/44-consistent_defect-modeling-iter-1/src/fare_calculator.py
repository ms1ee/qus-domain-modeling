"""
Fare and travel-time calculation for the Beijing Subway.

Fare structure (distances in kilometers):
    0 - 6 km      : 3 yuan
    6 - 12 km     : 4 yuan
    12 - 22 km    : 5 yuan
    22 - 32 km    : 6 yuan
    over 32 km    : 6 yuan + 1 yuan per additional 20 km (ceiling of fractions)

Boundary handling follows the PRD examples: 6 km -> 3 yuan, 12 km -> 4 yuan,
22 km -> 6 yuan, 32 km -> 6 yuan. Fractional distances above 32 km are rounded
up to the next extension step.
"""

import math

from models import Fare, FareTier

# Travel-time model constants.
MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0

EXTENSION_STEP_KM = 20.0
EXTENDED_BASE_PRICE = 6

# Fare tiers, kept as data for documentation and reporting purposes.
BASIC_FARE_TIERS = (
    FareTier(0.0, 6.0, 3, 0.0),
    FareTier(6.0, 12.0, 4, 0.0),
    FareTier(12.0, 22.0, 5, 0.0),
    FareTier(22.0, 32.0, 6, 0.0),
)
EXTENDED_FARE_TIER = FareTier(32.0, math.inf, EXTENDED_BASE_PRICE, EXTENSION_STEP_KM)


def _validate_distance(distance) -> float:
    """Validate a distance in meters and return it as float."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    value = float(distance)
    if math.isnan(value) or math.isinf(value):
        raise ValueError("distance must be a finite number")
    if value < 0:
        raise ValueError("distance cannot be negative")
    return value


def Sum_money(distance) -> int:
    """
    Calculate the subway fare for a travelled distance.

    Args:
        distance: Travelled distance in meters.

    Returns:
        int: Fare in yuan. A zero distance yields 0 yuan.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative, NaN or infinite.
    """
    meters = _validate_distance(distance)
    if meters == 0:
        return 0

    km = round(meters / 1000.0, 9)  # guard against floating point noise

    # Basic tiers (boundary values belong to the lower tier as in the PRD examples).
    if km <= BASIC_FARE_TIERS[0].max_distance_km:
        return BASIC_FARE_TIERS[0].price
    if km <= BASIC_FARE_TIERS[1].max_distance_km:
        return BASIC_FARE_TIERS[1].price
    if km < BASIC_FARE_TIERS[2].max_distance_km:
        return BASIC_FARE_TIERS[2].price
    if km <= BASIC_FARE_TIERS[3].max_distance_km:
        return BASIC_FARE_TIERS[3].price

    # Extended tier: ceiling of fractional extension steps.
    extra_steps = math.ceil((km - EXTENDED_FARE_TIER.min_distance_km) / EXTENSION_STEP_KM)
    return EXTENDED_BASE_PRICE + int(extra_steps)


def calculate_fare(distance) -> Fare:
    """Return a Fare object for the given distance in meters."""
    meters = _validate_distance(distance)
    return Fare(amount_yuan=Sum_money(meters), distance_kilometers=meters / 1000.0)


def calculate_estimated_time(distance, transfer_count) -> float:
    """
    Estimate travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line changes.

    Returns:
        float: Estimated minutes (about 1.5 min per km plus 5 min per transfer).
    """
    meters = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count cannot be negative")
    return (meters / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
