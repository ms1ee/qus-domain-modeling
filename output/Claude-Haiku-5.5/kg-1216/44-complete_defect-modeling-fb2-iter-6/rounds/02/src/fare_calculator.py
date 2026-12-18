"""Fare and travel-time calculation for Beijing Subway trips.

Fare structure (distances in kilometers, lower bound inclusive):

* 0-6 km: 3 yuan
* 6-12 km: 4 yuan
* 12-22 km: 5 yuan
* 22-32 km: 6 yuan
* 32 km and above: 7 yuan as the base, plus 1 yuan for every started 20 km
  block beyond 32 km. A partial block counts as a full block (ceiling rounding).
  For example: 32 km and 52 km cost 7 yuan, 52.5 km costs 8 yuan.
"""

import math

# (min_km, max_km, fare_yuan) tiers. A distance belongs to the tier whose
# lower bound it reaches and whose upper bound it stays below.
FARE_TIERS = [
    (0.0, 6.0, 3),
    (6.0, 12.0, 4),
    (12.0, 22.0, 5),
    (22.0, 32.0, 6),
]

EXTENSION_START_KM = 32.0
EXTENSION_STEP_KM = 20.0
EXTENSION_STEP_FARE = 1
EXTENSION_BASE_FARE = 7

# Average running speed of the subway including station dwell, in km/h.
AVERAGE_SPEED_KMH = 35.0
# Extra time spent for each transfer (walking and waiting), in minutes.
TRANSFER_TIME_MINUTES = 5.0


def _validate_distance(distance):
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if distance != distance:  # NaN check
        raise ValueError("distance must not be NaN")
    if distance < 0:
        raise ValueError("distance must be non-negative")


def Sum_money(distance) -> int:
    """Compute the subway fare in yuan for a trip of ``distance`` meters.

    Args:
        distance: Total travelled distance in meters.

    Returns:
        The fare in whole yuan.

    Raises:
        TypeError: If distance is not numeric.
        ValueError: If distance is negative or NaN.
    """
    _validate_distance(distance)
    km = distance / 1000.0
    for min_km, max_km, fare in FARE_TIERS:
        if min_km <= km < max_km:
            return fare

    # Extended tier (32 km and above): base fare plus one step per started
    # 20 km block beyond 32 km (ceiling rounding of partial blocks).
    excess_km = round(km - EXTENSION_START_KM, 9)
    blocks = math.ceil(excess_km / EXTENSION_STEP_KM)
    blocks = max(blocks, 1)
    return int(EXTENSION_BASE_FARE - EXTENSION_STEP_FARE + blocks * EXTENSION_STEP_FARE)


def calculate_estimated_time(distance, transfer_count) -> float:
    """Estimate the travel time in minutes.

    Args:
        distance: Total travelled distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        Estimated travel time in minutes, rounded to two decimals.

    Raises:
        TypeError: If distance is not numeric.
        ValueError: If distance or transfer_count is negative.
    """
    _validate_distance(distance)
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    running_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    transfer_minutes = transfer_count * TRANSFER_TIME_MINUTES
    return round(running_minutes + transfer_minutes, 2)
