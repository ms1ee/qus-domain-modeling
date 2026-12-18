"""Fare calculation based on the Beijing Subway fare structure.

Fare structure (distance rounded UP to whole kilometers):
  0  - 6  km : 3 yuan   (6 km inclusive)
  6  - 12 km : 4 yuan   (12 km inclusive)
  12 - 22 km : 5 yuan   (22 km inclusive)
  22 - 32 km : 6 yuan   (32 km inclusive)
  > 32 km    : 6 yuan + 1 yuan for every started 20 km beyond 32 km
               (e.g. 33-52 km -> 7 yuan, 53-72 km -> 8 yuan)
"""

METERS_PER_KM = 1000

# (inclusive upper bound in km, fare in yuan) for the tiered section.
FARE_TIERS = [(6, 3), (12, 4), (22, 5), (32, 6)]
EXTENSION_BASE_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_BASE_FARE = 6

# Travel-time model parameters.
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MIN = 5.0


def _validate_distance(distance):
    """Validate that distance is a non-negative number of meters.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative.
    """
    if not isinstance(distance, (int, float)) or isinstance(distance, bool):
        raise TypeError("distance must be a number of meters")
    if distance < 0:
        raise ValueError("distance must be non-negative")


def _ceil_km(distance):
    """Round a distance in meters up to whole kilometers using integer math.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative.
    """
    _validate_distance(distance)
    meters = int(distance) if float(distance).is_integer() else distance
    if isinstance(meters, int):
        return -(-meters // METERS_PER_KM)
    # Fractional meters: round up to the next whole meter first, then to km.
    whole_meters = -int(-meters // 1)
    return -(-whole_meters // METERS_PER_KM)


def Sum_money(distance):
    """Compute the subway fare for a travel distance.

    Args:
        distance: Travel distance in meters.

    Returns:
        Fare in yuan (int).

    Raises:
        TypeError: If distance is not numeric.
        ValueError: If distance is negative.
    """
    km = _ceil_km(distance)
    for upper, fare in FARE_TIERS:
        if km <= upper:
            return fare
    extra_km = km - EXTENSION_BASE_KM
    return EXTENSION_BASE_FARE + (extra_km + EXTENSION_STEP_KM - 1) // EXTENSION_STEP_KM


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of line transfers.

    Returns:
        Estimated time in minutes (float, one decimal place).

    Raises:
        TypeError: If distance is not numeric.
        ValueError: If distance or transfer_count is negative.
    """
    _validate_distance(distance)
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    travel_min = (distance / METERS_PER_KM) / AVERAGE_SPEED_KMH * 60.0
    transfer_min = transfer_count * TRANSFER_TIME_MIN
    return round(travel_min + transfer_min, 1)
