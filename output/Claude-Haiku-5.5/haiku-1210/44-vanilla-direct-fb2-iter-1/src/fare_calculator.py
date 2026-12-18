"""Beijing Subway fare calculation and travel time estimation."""
import math

# Basic and progressive tiers as (lower bound in meters inclusive, fare in yuan).
# Left-closed, right-open intervals: a distance equal to a boundary enters the next tier.
FARE_TIERS = (
    (0, 3),       # 0 - 6 km
    (6000, 4),    # 6 - 12 km
    (12000, 5),   # 12 - 22 km
    (22000, 6),   # 22 - 32 km
)

# Extended tier: from 32 km upwards, +1 yuan per additional 20 km.
EXTENDED_TIER_START = 32000
EXTENDED_BASE_FARE = 7
EXTENDED_STEP_METERS = 20000

MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def Sum_money(distance) -> int:
    """Return the fare in yuan for a travelled distance given in meters.

    Fractional distances are rounded up to the next whole meter before tier lookup.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance):
        raise ValueError("distance must not be NaN")
    if math.isinf(distance):
        raise ValueError("distance must be finite")
    if distance < 0:
        raise ValueError("distance must be non-negative")

    meters = math.ceil(distance)

    if meters >= EXTENDED_TIER_START:
        extra_steps = (meters - EXTENDED_TIER_START) // EXTENDED_STEP_METERS
        return EXTENDED_BASE_FARE + int(extra_steps)

    fare = FARE_TIERS[0][1]
    for lower_bound, price in FARE_TIERS:
        if meters >= lower_bound:
            fare = price
    return int(fare)


def calculate_estimated_time(distance, transfer_count) -> float:
    """Estimate travel time in minutes.

    Args:
        distance: travelled distance in meters.
        transfer_count: number of transfers.

    Returns:
        Estimated time in minutes (about 1.5 min per km plus about 5 min per transfer).
    """
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    return (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
