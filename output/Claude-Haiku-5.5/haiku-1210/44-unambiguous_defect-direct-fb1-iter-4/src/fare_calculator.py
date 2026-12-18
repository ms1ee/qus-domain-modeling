"""Fare and travel-time calculation based on the Beijing Subway fare structure."""

import math
import numbers

# Basic and progressive tiers: (exclusive upper bound in meters, fare in yuan).
# A distance d falls into the first tier whose bound is strictly greater than d,
# so 6000 m -> 4 yuan, 12000 m -> 5 yuan, 22000 m -> 6 yuan, 32000 m -> 7 yuan.
BASIC_FARE_TIERS = (
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
)

# Extended tier: from 32 km onwards, +1 yuan for every further 20 km.
EXTENDED_START_METERS = 32000
EXTENDED_BASE_FARE = 7
EXTENDED_STEP_METERS = 20000

# Travel-time model parameters.
AVERAGE_SPEED_KMH = 35.0        # average train speed including stops
TRANSFER_MINUTES = 4.0          # walking and waiting time per transfer
BOARDING_MINUTES = 2.0          # fixed overhead for any journey


def _validate_distance(distance):
    """Validate a distance value in meters and return it as a float."""
    if isinstance(distance, bool) or not isinstance(distance, numbers.Real):
        raise TypeError("distance must be a real number of meters")
    value = float(distance)
    if math.isnan(value) or math.isinf(value):
        raise ValueError("distance must be a finite number")
    if value < 0:
        raise ValueError("distance cannot be negative")
    return value


def Sum_money(distance):
    """Calculate the subway fare in yuan for a travelled distance.

    Fractional meters are rounded up to the next whole meter before the tier
    lookup, so the fare is never under-charged at a tier boundary.

    Args:
        distance: travelled distance in meters.

    Returns:
        Fare in yuan (int).

    Raises:
        TypeError: if distance is not a number.
        ValueError: if distance is negative, NaN or infinite.
    """
    value = _validate_distance(distance)
    meters = math.ceil(value)
    for upper_bound, fare in BASIC_FARE_TIERS:
        if meters < upper_bound:
            return fare
    extra_steps = (meters - EXTENDED_START_METERS) // EXTENDED_STEP_METERS
    return EXTENDED_BASE_FARE + int(extra_steps)


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    The estimate combines in-train travel time at the average speed, a fixed
    boarding overhead, and a fixed penalty per transfer.

    Args:
        distance: travelled distance in meters.
        transfer_count: number of line transfers along the route.

    Returns:
        Estimated time in minutes (float, rounded to one decimal place).
    """
    value = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count cannot be negative")
    if value == 0:
        return 0.0
    meters_per_minute = AVERAGE_SPEED_KMH * 1000.0 / 60.0
    minutes = value / meters_per_minute + BOARDING_MINUTES + transfer_count * TRANSFER_MINUTES
    return round(minutes, 1)
