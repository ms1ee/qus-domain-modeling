"""Beijing Subway fare calculation and travel time estimation."""
import math
from numbers import Real

# Basic and progressive tiers: (lower bound in meters inclusive, fare in yuan).
# Intervals are left-closed, right-open, so a boundary value belongs to the
# next higher tier.
FARE_TIERS = (
    (0, 3),       # 0-6 km
    (6000, 4),    # 6-12 km
    (12000, 5),   # 12-22 km
    (22000, 6),   # 22-32 km
)
EXTENDED_START_M = 32000   # extended tier starts here with 7 yuan
EXTENDED_STEP_M = 20000    # +1 yuan per additional 20 km
EXTENDED_BASE_FARE = 7

MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


class FareError(ValueError):
    """Raised when fare or time calculation receives invalid input."""


def Sum_money(distance):
    """Return the subway fare in yuan for a travel distance in meters.

    Fractional distances are rounded up to the next whole meter (ceiling)
    before the tier lookup.

    Args:
        distance: travelled distance in meters (non-negative real number).

    Returns:
        int fare in yuan.

    Raises:
        FareError: if the distance is not a finite non-negative number.
    """
    if isinstance(distance, bool) or not isinstance(distance, Real):
        raise FareError("distance must be a real number, got %r" % (distance,))
    if math.isnan(distance) or math.isinf(distance) or distance < 0:
        raise FareError("distance must be a finite non-negative number")

    meters = math.ceil(distance)
    fare = FARE_TIERS[0][1]
    for lower, tier_fare in FARE_TIERS:
        if meters >= lower:
            fare = tier_fare
    if meters >= EXTENDED_START_M:
        fare = EXTENDED_BASE_FARE + (meters - EXTENDED_START_M) // EXTENDED_STEP_M
    return int(fare)


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Uses about 1.5 minutes per kilometer plus about 5 minutes per transfer.

    Args:
        distance: travelled distance in meters.
        transfer_count: number of transfers.

    Returns:
        float estimated time in minutes, rounded to 2 decimals.

    Raises:
        FareError: if arguments are negative or not numeric.
    """
    if isinstance(distance, bool) or not isinstance(distance, Real) or distance < 0:
        raise FareError("distance must be a non-negative number")
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise FareError("transfer_count must be a non-negative integer")
    minutes = (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
    return round(float(minutes), 2)
