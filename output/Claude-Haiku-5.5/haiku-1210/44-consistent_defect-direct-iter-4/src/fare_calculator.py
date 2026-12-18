"""Beijing Subway fare calculation and travel-time estimation."""

import math

# (exclusive upper bound in meters, fare in yuan); intervals are left-closed, right-open.
BASE_TIERS = (
    (6000, 3),    # 0 - 6 km      -> 3 yuan
    (12000, 4),   # 6 - 12 km     -> 4 yuan
    (22000, 5),   # 12 - 22 km    -> 5 yuan
    (32000, 6),   # 22 - 32 km    -> 6 yuan
)
EXTENDED_START_M = 32000       # extended tier starts at 32 km
EXTENDED_BASE_FARE = 7         # fare for 32 - 52 km
EXTENDED_STEP_M = 20000        # +1 yuan for every additional 20 km

MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def Sum_money(distance):
    """Return the subway fare in yuan for a travel distance given in meters.

    Fractional meters are rounded up (ceiling). Boundary values belong to the
    next higher tier, e.g. 6000 m -> 4 yuan, 32000 m -> 7 yuan.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("Distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("Distance must be a finite number")
    if distance < 0:
        raise ValueError("Distance must not be negative")

    meters = math.ceil(distance)
    for upper_bound, fare in BASE_TIERS:
        if meters < upper_bound:
            return fare
    return EXTENDED_BASE_FARE + (meters - EXTENDED_START_M) // EXTENDED_STEP_M


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Uses about 1.5 minutes per kilometer plus about 5 minutes per transfer.
    distance is in meters.
    """
    if distance < 0:
        raise ValueError("Distance must not be negative")
    if transfer_count < 0:
        raise ValueError("Transfer count must not be negative")
    return (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
