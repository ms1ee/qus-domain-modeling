"""Beijing Subway fare calculation.

Fare structure (distances are compared in meters, left-closed right-open
intervals apply at the boundaries, so a boundary value enters the next tier):

    distance <= 6 km        : 3 yuan
    6 km  < distance <= 12 km: 4 yuan
    12 km < distance < 22 km : 5 yuan
    22 km <= distance <= 32 km: 6 yuan
    distance > 32 km        : 7 yuan for 32-52 km, 8 yuan for 52-72 km, ...
                              (+1 yuan per additional 20 km)

Fractional distances are rounded up (ceiling) to a whole meter first.
"""

import math

BASE_FARE = 3
EXTENDED_STEP_M = 20000
EXTENDED_START_M = 32000

# Human-readable fare table (lower bound inclusive, meters, yuan).
FARE_TABLE = (
    (0, 3),
    (6001, 4),
    (12001, 5),
    (22000, 6),
    (32001, 7),
)

MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def Sum_money(distance):
    """Calculate the subway fare for a travelled distance.

    Args:
        distance: Distance in meters (int or float; fractions are rounded up).

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If distance is not a real number.
        ValueError: If distance is negative or not finite.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must not be negative")

    meters = math.ceil(distance)

    if meters <= 6000:
        return 3
    if meters <= 12000:
        return 4
    if meters < 22000:
        return 5
    if meters <= 32000:
        return 6
    # Extended tier: 7 yuan for 32-52 km, 8 yuan for 52-72 km, etc.
    return 7 + (meters - EXTENDED_START_M) // EXTENDED_STEP_M


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Distance in meters.
        transfer_count: Number of transfers.

    Returns:
        float: Estimated time in minutes (about 1.5 min per km plus about
        5 min per transfer).

    Raises:
        TypeError / ValueError: On invalid input.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if distance < 0:
        raise ValueError("distance must not be negative")
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    return (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
