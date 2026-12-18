"""Beijing Subway fare calculation and travel time estimation."""

import math

# Fare structure (distances in meters).
BASIC_FARE_YUAN = 3
PROGRESSIVE_TIERS = (
    (6000, 4),    # 6-12 km
    (12000, 5),   # 12-22 km
    (22000, 6),   # 22-32 km
)
EXTENDED_START_M = 32000
EXTENDED_BASE_FARE_YUAN = 7
EXTENDED_STEP_M = 20000

# Travel time model.
AVERAGE_SPEED_KMH = 35.0
BOARDING_TIME_MIN = 2.0
TRANSFER_TIME_MIN = 5.0


def Sum_money(distance):
    """Calculate the subway fare for a travelled distance.

    Tiers:
        0-6 km: 3 yuan (below 6000 m)
        6-12 km: 4 yuan (6000 m up to 12000 m)
        12-22 km: 5 yuan (12000 m up to 22000 m)
        22-32 km: 6 yuan (22000 m up to 32000 m)
        32 km and above: 7 yuan, +1 yuan for every further 20 km.
    Fractional meters are rounded up before classification.

    Args:
        distance: Distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        ValueError: If the distance is not a finite non-negative number.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError(f"Distance must be a number, got {distance!r}")
    if not math.isfinite(distance) or distance < 0:
        raise ValueError(f"Distance must be a finite non-negative number, got {distance}")
    meters = math.ceil(distance)
    if meters < PROGRESSIVE_TIERS[0][0]:
        return BASIC_FARE_YUAN
    for limit, fare in PROGRESSIVE_TIERS[1:]:
        if meters < limit:
            return PROGRESSIVE_TIERS[PROGRESSIVE_TIERS.index((limit, fare)) - 1][1]
    # Above 22 km loop above handled tiers up to 22 km; check 22-32 km explicitly.
    if meters < EXTENDED_START_M:
        return PROGRESSIVE_TIERS[-1][1]
    return EXTENDED_BASE_FARE_YUAN + (meters - EXTENDED_START_M) // EXTENDED_STEP_M


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    The estimate combines in-train time at an average speed, a fixed
    boarding time, and a fixed penalty per transfer.

    Args:
        distance: Distance in meters.
        transfer_count: Number of transfers.

    Returns:
        float: Estimated travel time in minutes.

    Raises:
        ValueError: If inputs are negative or invalid.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance < 0:
        raise ValueError("Distance must be a non-negative number")
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("Transfer count must be a non-negative integer")
    in_train = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return float(in_train + BOARDING_TIME_MIN + transfer_count * TRANSFER_TIME_MIN)
