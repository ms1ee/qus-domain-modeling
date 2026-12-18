"""Beijing Subway fare calculation and travel time estimation.

Fare structure (distances are rounded up to whole kilometers first):
    [0, 6) km    : 3 yuan
    [6, 12) km   : 4 yuan
    [12, 22) km  : 5 yuan
    [22, 32] km  : 6 yuan
    beyond 32 km : 6 yuan + 1 yuan for every started 20 km block beyond 32 km
"""

import math

# (start_km inclusive, end_km exclusive, fare_yuan) for the progressive tiers.
FARE_TIERS = (
    (0, 6, 3),
    (6, 12, 4),
    (12, 22, 5),
    (22, 32, 6),
)
# The last tier (22-32 km) also covers exactly 32 km.
EXTENSION_START_KM = 32
EXTENSION_INTERVAL_KM = 20
EXTENSION_INCREMENT_YUAN = 1

# Assumed average operating speed and in-station transfer time for estimates.
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MINUTES = 4.0


def chargeable_km(distance):
    """Convert a distance in meters to the chargeable whole kilometers (ceiling rounding).

    Args:
        distance: Distance in meters (non-negative number).

    Returns:
        int: Distance in kilometers rounded up.

    Raises:
        ValueError: If the distance is negative or not a finite number.
    """
    if not isinstance(distance, (int, float)) or isinstance(distance, bool):
        raise ValueError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be finite")
    if distance < 0:
        raise ValueError("distance must be non-negative")
    km = distance / 1000.0
    # round() guards against floating point noise such as 6000.0000000001 m.
    return int(math.ceil(round(km, 9)))


def Sum_money(distance):
    """Calculate the subway fare for a travelled distance.

    Args:
        distance: Travelled distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        ValueError: If the distance is invalid.
    """
    km = chargeable_km(distance)

    if km < EXTENSION_START_KM:
        for start_km, end_km, fare in FARE_TIERS:
            if start_km <= km < end_km:
                return fare
        # Only reachable if FARE_TIERS does not cover [0, 32); keep the last tier fare.
        return FARE_TIERS[-1][2]

    # Beyond 32 km: base fare of the last tier plus one yuan per started 20 km block.
    base_fare = FARE_TIERS[-1][2]
    over = km - EXTENSION_START_KM
    blocks = (over + EXTENSION_INTERVAL_KM - 1) // EXTENSION_INTERVAL_KM
    return base_fare + blocks * EXTENSION_INCREMENT_YUAN


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line transfers on the route.

    Returns:
        float: Estimated travel time in minutes.

    Raises:
        ValueError: If the distance or transfer count is invalid.
    """
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    riding_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return riding_minutes + transfer_count * TRANSFER_TIME_MINUTES
