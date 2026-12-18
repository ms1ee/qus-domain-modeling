"""Fare calculation based on the Beijing Subway fare structure.

Fare tiers (distance in whole kilometers after ceiling rounding; intervals are
left-closed, so a boundary value is charged at the next higher tier):

    [0, 6)   km -> 3 yuan
    [6, 12)  km -> 4 yuan
    [12, 22) km -> 5 yuan
    [22, 32) km -> 6 yuan
    >= 32    km -> 7 yuan, plus 1 yuan for every additional 20 km
                   (32-52: 7, 52-72: 8, ...)
"""
import math

# (lower bound in km, fare in yuan) for the basic and progressive tiers.
FARE_TIERS = (
    (0, 3),
    (6, 4),
    (12, 5),
    (22, 6),
)
EXTENDED_START_KM = 32
EXTENDED_BASE_FARE = 7
EXTENDED_STEP_KM = 20

# Estimated time model.
MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def Sum_money(distance):
    """Return the fare in yuan (int) for a travel distance given in meters.

    Fractional kilometers are rounded up (ceiling) before tier lookup, so
    6000 m -> 4 yuan, 12000 m -> 5 yuan, 22000 m -> 6 yuan, 32000 m -> 7 yuan.
    Raises ValueError for negative or non-numeric distances.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError(f"distance must be a number of meters, got {distance!r}")
    if distance < 0 or math.isnan(distance) or math.isinf(distance):
        raise ValueError(f"distance must be a finite non-negative number, got {distance!r}")

    km = math.ceil(distance / 1000)

    if km >= EXTENDED_START_KM:
        return EXTENDED_BASE_FARE + (km - EXTENDED_START_KM) // EXTENDED_STEP_KM

    fare = None
    for lower, tier_fare in FARE_TIERS:
        if km >= lower:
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
