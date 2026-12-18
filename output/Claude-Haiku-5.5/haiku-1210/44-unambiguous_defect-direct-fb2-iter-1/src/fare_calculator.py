"""Fare and travel-time calculation for the Beijing Subway."""

import math

# (lower bound in meters inclusive, fare in yuan), ascending by distance.
FARE_TIERS = (
    (0, 3),
    (6000, 4),
    (12000, 5),
    (22000, 6),
    (32000, 7),
)
EXTENDED_TIER_START_M = 32000
EXTENDED_FARE_STEP_M = 20000   # +1 yuan for every 20 km beyond 32 km

AVERAGE_SPEED_KMH = 35.0       # average running speed including stops
TRANSFER_MINUTES = 5.0         # walking and waiting time per line change


def _validate_distance(distance):
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError(f"distance must be a number of meters, got {distance!r}")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be finite")
    if distance < 0:
        raise ValueError("distance must not be negative")
    return distance


def Sum_money(distance):
    """Return the subway fare in yuan for a travelled distance in meters.

    Fractional meters are rounded up. Tiers:
        0 - <6 km: 3 yuan; 6 - <12 km: 4 yuan; 12 - <22 km: 5 yuan;
        22 - <32 km: 6 yuan; >= 32 km: 7 yuan plus 1 yuan per further 20 km.

    Raises:
        TypeError: if distance is not numeric.
        ValueError: if distance is negative, NaN or infinite.
    """
    meters = math.ceil(_validate_distance(distance))
    if meters >= EXTENDED_TIER_START_M:
        base_fare = FARE_TIERS[-1][1]
        extra_steps = (meters - EXTENDED_TIER_START_M) // EXTENDED_FARE_STEP_M
        return base_fare + extra_steps
    fare = FARE_TIERS[0][1]
    for threshold, amount in FARE_TIERS:
        if meters >= threshold:
            fare = amount
    return fare


def calculate_estimated_time(distance, transfer_count):
    """Return the estimated travel time in minutes as a float.

    The estimate is the in-vehicle time at the average speed plus a fixed
    time for each line change.

    Args:
        distance: travelled distance in meters.
        transfer_count: number of line changes.

    Raises:
        TypeError: if distance is not numeric.
        ValueError: if distance is negative/non-finite or transfer_count is invalid.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) \
            or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    km = distance / 1000.0
    return float(km / AVERAGE_SPEED_KMH * 60.0 + transfer_count * TRANSFER_MINUTES)
