"""Beijing Subway fare calculation based on travelled distance."""

import math

# Speed and transfer time model used for estimated travel time.
MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0

# Fare tier thresholds in meters. Intervals are left-closed and right-open:
# a distance equal to a boundary belongs to the next higher tier.
TIER_1_MAX_M = 6000     # below 6 km -> 3 yuan
TIER_2_MAX_M = 12000    # 6 km (inclusive) to 12 km -> 4 yuan
TIER_3_MAX_M = 22000    # 12 km (inclusive) to 22 km -> 5 yuan
TIER_4_MAX_M = 32000    # 22 km (inclusive) to 32 km -> 6 yuan
EXTENDED_START_M = 32000  # 32 km (inclusive) and beyond -> extended tier
EXTENDED_BASE_PRICE = 7   # price at the start of the extended tier
EXTENDED_STEP_M = 20000   # +1 yuan for every further 20 km


def Sum_money(distance: float) -> int:
    """Calculate the subway fare for a travelled distance.

    Fare structure (distances in meters, left-closed/right-open tiers):
        [0, 6000)          -> 3 yuan
        [6000, 12000)      -> 4 yuan
        [12000, 22000)     -> 5 yuan
        [22000, 32000)     -> 6 yuan
        [32000, ...)       -> 7 yuan, plus 1 yuan for every further 20 km
                              (32-52 km: 7 yuan, 52-72 km: 8 yuan)

    Fractional meters are rounded up to the next whole meter before the tier
    lookup, so the ceiling rounding rule is applied to fractional distances.

    Args:
        distance: Travelled distance in meters.

    Returns:
        The fare in yuan.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative or NaN.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or distance < 0:
        raise ValueError("distance must be a non-negative number of meters")

    meters = math.ceil(round(distance, 6))
    if meters < TIER_1_MAX_M:
        return 3
    if meters < TIER_2_MAX_M:
        return 4
    if meters < TIER_3_MAX_M:
        return 5
    if meters < TIER_4_MAX_M:
        return 6
    return EXTENDED_BASE_PRICE + (meters - EXTENDED_START_M) // EXTENDED_STEP_M


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate the travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line transfers.

    Returns:
        Estimated time in minutes (1.5 min per km plus 5 min per transfer).
    """
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    return (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
