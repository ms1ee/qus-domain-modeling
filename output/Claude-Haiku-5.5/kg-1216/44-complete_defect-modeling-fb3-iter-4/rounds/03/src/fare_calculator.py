"""Beijing Subway fare calculation and travel time estimation.

Fare structure (distances are rounded up to whole kilometers first):
    [0, 6] km    : 3 yuan
    (6, 12] km   : 4 yuan
    (12, 22] km  : 5 yuan
    (22, 32] km  : 6 yuan
    beyond 32 km : 6 yuan + 1 yuan for every full 20 km beyond 32 km,
                   i.e. 6 + floor((km - 32) / 20)
"""

import math

# (start_km exclusive, end_km inclusive, fare_yuan) for the progressive tiers.
FARE_TIERS = (
    (0, 6, 3),
    (6, 12, 4),
    (12, 22, 5),
    (22, 32, 6),
)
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
        TypeError: If the distance is not a number.
        ValueError: If the distance is negative or not finite.
    """
    if not isinstance(distance, (int, float)) or isinstance(distance, bool):
        raise TypeError("distance must be a number of meters")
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
        TypeError: If the distance is not a number.
        ValueError: If the distance is negative or not finite.
    """
    km = chargeable_km(distance)

    for start_km, end_km, fare in FARE_TIERS:
        if start_km < km <= end_km:
            return fare
    if km <= FARE_TIERS[0][1]:
        return FARE_TIERS[0][2]

    # Beyond 32 km: base fare of the last tier plus one yuan per full 20 km.
    base_fare = FARE_TIERS[-1][2]
    steps = (km - EXTENSION_START_KM) // EXTENSION_INTERVAL_KM
    return base_fare + steps * EXTENSION_INCREMENT_YUAN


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
