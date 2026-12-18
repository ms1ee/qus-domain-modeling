"""Fare calculation based on the Beijing Subway fare structure and travel time estimation."""

import math

# Basic and progressive tiers: (upper bound in meters, fare in yuan).
# A distance d falls into the first tier whose upper bound is greater than d,
# so 6000 m is already charged 4 yuan and 12000 m 5 yuan, and so on.
BASIC_TIERS = (
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
)
EXTENDED_THRESHOLD_METERS = 32000     # extended tier starts at 32 km
EXTENDED_BASE_FARE = 7                # fare at exactly 32 km
EXTENDED_STEP_METERS = 20000          # +1 yuan for every 20 km beyond 32 km

AVERAGE_SPEED_KMH = 35.0              # average running speed including stops
TRANSFER_MINUTES = 4.0                # walking and waiting time per transfer


def _validate_distance(distance):
    """Validate a distance in meters and return it as a float rounded up to whole meters.

    Used by fare calculation, where fractional meters are rounded up.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError(f"distance must be a number of meters, got {type(distance).__name__}")
    if math.isnan(distance) or distance < 0:
        raise ValueError(f"distance must be a non-negative number, got {distance}")
    return math.ceil(distance)  # fractional meters are rounded up


def _validate_raw_distance(distance):
    """Validate a distance in meters without any rounding."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError(f"distance must be a number of meters, got {type(distance).__name__}")
    if math.isnan(distance) or distance < 0:
        raise ValueError(f"distance must be a non-negative number, got {distance}")
    return float(distance)


def Sum_money(distance):
    """Return the subway fare in yuan for a travel distance given in meters.

    Tiers:
        0 - 6 km: 3 yuan; 6 - 12 km: 4 yuan; 12 - 22 km: 5 yuan; 22 - 32 km: 6 yuan;
        32 km and above: 7 yuan, plus 1 yuan for every further 20 km.

    Boundary values enter the next tier (6000 m -> 4 yuan, 12000 m -> 5 yuan,
    22000 m -> 6 yuan, 32000 m -> 7 yuan).

    Args:
        distance: Distance in meters.

    Returns:
        int: Fare in yuan.
    """
    meters = _validate_distance(distance)
    for upper_bound, fare in BASIC_TIERS:
        if meters < upper_bound:
            return fare
    return EXTENDED_BASE_FARE + (meters - EXTENDED_THRESHOLD_METERS) // EXTENDED_STEP_METERS


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes from distance (meters) and number of transfers.

    The estimate is the riding time at the average running speed plus a fixed
    walking/waiting time for every transfer. No rounding is applied.

    Args:
        distance: Distance in meters.
        transfer_count: Number of transfers.

    Returns:
        float: Estimated travel time in minutes.

    Raises:
        TypeError / ValueError: For invalid distance or transfer count.
    """
    meters = _validate_raw_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    riding = meters / 1000.0 / AVERAGE_SPEED_KMH * 60.0
    return float(riding + transfer_count * TRANSFER_MINUTES)
