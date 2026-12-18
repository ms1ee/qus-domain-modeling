"""Beijing Subway fare calculation and travel-time estimation."""

import math

# Fare tiers for distances up to 32 km: (upper bound in meters, fare in yuan).
# A distance strictly below the bound falls into that tier, so a distance equal
# to a bound "enters" the next tier.
BASE_FARE_TIERS = (
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
)
EXTENDED_TIER_START_M = 32000     # fare 7 yuan starts at 32 km
EXTENDED_FARE_START_YUAN = 7
EXTENDED_STEP_M = 20000           # +1 yuan per 20 km beyond 32 km

AVERAGE_SPEED_KMH = 35.0          # average operating speed including stops
TRANSFER_TIME_MIN = 3.0           # walking/waiting time per transfer
BOARDING_TIME_MIN = 2.0           # fixed boarding allowance per trip


def _validate_distance(distance):
    """Validate a distance in meters and return it as a float."""
    if distance is None or isinstance(distance, bool):
        raise TypeError("Distance must be a number of meters")
    try:
        value = float(distance)
    except (TypeError, ValueError) as exc:
        raise TypeError("Distance must be a number of meters") from exc
    if math.isnan(value) or math.isinf(value):
        raise ValueError("Distance must be a finite number")
    if value < 0:
        raise ValueError("Distance must be non-negative")
    return value


def Sum_money(distance):
    """Calculate the subway fare in yuan for a travel distance.

    Fare structure:
        0 - <6 km        : 3 yuan
        6 - <12 km       : 4 yuan
        12 - <22 km      : 5 yuan
        22 - <32 km      : 6 yuan
        >= 32 km         : 7 yuan, plus 1 yuan for every further 20 km
                           (or part thereof)

    Fractional meters are rounded up, so 5999.5 m is charged as 6000 m.

    Args:
        distance: Travel distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError / ValueError: If the distance is not a valid non-negative number.
    """
    value = _validate_distance(distance)
    meters = math.ceil(value)

    for bound, fare in BASE_FARE_TIERS:
        if meters < bound:
            return fare

    extra_meters = meters - EXTENDED_TIER_START_M
    return EXTENDED_FARE_START_YUAN + extra_meters // EXTENDED_STEP_M


def describe_fare_tier(distance):
    """Return a human-readable description of the fare tier for a distance."""
    fare = Sum_money(distance)
    meters = math.ceil(_validate_distance(distance))
    if meters < 6000:
        tier = "Basic tier (0-6 km)"
    elif meters < 12000:
        tier = "Progressive tier (6-12 km)"
    elif meters < 22000:
        tier = "Progressive tier (12-22 km)"
    elif meters < 32000:
        tier = "Progressive tier (22-32 km)"
    else:
        tier = "Extended tier (over 32 km)"
    return f"{tier}: {fare} yuan"


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    The estimate combines in-train time (distance at an average speed of
    35 km/h), a fixed boarding allowance, and about 3 minutes per transfer.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of line transfers.

    Returns:
        float: Estimated travel time in minutes, rounded to one decimal place.
    """
    value = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")

    travel_minutes = (value / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = travel_minutes + BOARDING_TIME_MIN + transfer_count * TRANSFER_TIME_MIN
    return round(total, 1)
