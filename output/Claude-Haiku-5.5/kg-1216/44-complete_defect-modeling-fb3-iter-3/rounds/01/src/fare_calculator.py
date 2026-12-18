"""Beijing Subway fare calculation and travel time estimation.

Fare structure:
    0-6 km    : 3 yuan
    6-12 km   : 4 yuan
    12-22 km  : 5 yuan
    22-32 km  : 6 yuan
    over 32 km: 6 yuan + 1 yuan for every further (or partial) 20 km

Distances are rounded up to the next whole kilometer before tier lookup
(ceiling rounding of fractional distances).
"""

import math
from dataclasses import dataclass

# Upper bound used for the open-ended extended tier.
UNBOUNDED_KM = float("inf")


@dataclass(frozen=True)
class FareTier:
    """One distance band of the fare structure.

    Attributes:
        min_distance: lower bound of the band in km (exclusive, except the first band).
        max_distance: upper bound of the band in km (inclusive).
        base_fare: fare in yuan for the band.
        increment_fare: extra yuan added per increment_interval km beyond the band start.
        increment_interval: length in km of each increment step (0 for fixed fare bands).
    """

    min_distance: float
    max_distance: float
    base_fare: int
    increment_fare: int = 0
    increment_interval: float = 0.0


# Fixed-fare bands followed by the extended band.
FARE_TIERS = (
    FareTier(0.0, 6.0, 3),
    FareTier(6.0, 12.0, 4),
    FareTier(12.0, 22.0, 5),
    FareTier(22.0, 32.0, 6),
    FareTier(32.0, UNBOUNDED_KM, 6, increment_fare=1, increment_interval=20.0),
)


def _validate_distance(distance) -> None:
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must not be negative")


def Sum_money(distance) -> int:
    """Calculate the Beijing Subway fare in yuan for a distance in meters.

    Args:
        distance: total travelled distance in meters.

    Returns:
        Fare amount in yuan (integer). Any distance within the first band
        (including zero) costs the first band's base fare of 3 yuan.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative, NaN or infinite.
    """
    _validate_distance(distance)
    # Ceiling rounding of fractional kilometers (rounding guards float noise).
    km = math.ceil(round(distance / 1000.0, 9))
    # Zero distance still falls in the first (0-6 km) band.
    if km <= 0:
        km = 0
    for tier in FARE_TIERS:
        if km <= tier.max_distance:
            if tier.increment_interval > 0:
                steps = math.ceil((km - tier.min_distance) / tier.increment_interval)
                return tier.base_fare + steps * tier.increment_fare
            return tier.base_fare
    # Unreachable because the last tier is unbounded; kept for safety.
    raise ValueError("no fare tier matches the given distance")


# Average running speed of trains including stops, in km/h.
AVERAGE_SPEED_KMH = 35.0
# Walking and waiting time added per transfer, in minutes.
TRANSFER_TIME_MINUTES = 4.0


def calculate_estimated_time(distance, transfer_count) -> float:
    """Estimate travel time in minutes.

    Args:
        distance: total distance in meters.
        transfer_count: number of transfers on the route.

    Returns:
        Estimated travel time in minutes, rounded to two decimals.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    running_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return round(running_minutes + transfer_count * TRANSFER_TIME_MINUTES, 2)
