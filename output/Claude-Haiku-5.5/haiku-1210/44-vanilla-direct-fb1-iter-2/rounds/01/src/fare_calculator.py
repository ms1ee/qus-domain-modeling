"""Fare calculation based on the Beijing Subway fare structure.

Fare tiers (distance in meters, intervals are left-closed, so a boundary value
is charged at the next higher tier):

    [0, 6000)      m -> 3 yuan
    [6000, 12000)  m -> 4 yuan
    [12000, 22000) m -> 5 yuan
    [22000, 32000) m -> 6 yuan
    >= 32000       m -> 7 yuan, plus 1 yuan for every additional 20 km
                        (32-52 km: 7, 52-72 km: 8, ...)
"""

# (lower bound in meters, fare in yuan) for the basic and progressive tiers.
FARE_TIERS = (
    (0, 3),
    (6000, 4),
    (12000, 5),
    (22000, 6),
)
EXTENDED_START_M = 32000
EXTENDED_BASE_FARE = 7
EXTENDED_STEP_M = 20000

# Estimated time model.
MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def Sum_money(distance):
    """Return the fare in yuan (int) for a travel distance given in meters.

    Boundary values belong to the next higher tier (left-closed intervals):
    6000 m -> 4 yuan, 12000 m -> 5 yuan, 22000 m -> 6 yuan, 32000 m -> 7 yuan.
    Raises ValueError for negative, non-finite or non-numeric distances.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError(f"distance must be a number of meters, got {distance!r}")
    if distance != distance or distance in (float("inf"), float("-inf")):
        raise ValueError(f"distance must be finite, got {distance!r}")
    if distance < 0:
        raise ValueError(f"distance must be non-negative, got {distance!r}")

    if distance >= EXTENDED_START_M:
        extra_steps = int((distance - EXTENDED_START_M) // EXTENDED_STEP_M)
        return EXTENDED_BASE_FARE + extra_steps

    fare = None
    for lower, tier_fare in FARE_TIERS:
        if distance >= lower:
            fare = tier_fare
    return int(fare)


def calculate_estimated_time(distance, transfer_count):
    """Return the estimated travel time in minutes.

    distance: meters. Uses about 1.5 minutes per kilometer plus about 5 minutes per transfer.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance < 0:
        raise ValueError(f"distance must be a non-negative number of meters, got {distance!r}")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    return (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
