"""Fare and travel-time calculation for the Beijing Subway.

Fare rules (distances in meters, interval boundaries follow the PRD examples):
  * up to 6000 m            -> 3 yuan
  * 6000 m < d <= 12000 m   -> 4 yuan   (12000 m -> 4 yuan)
  * 12000 m < d < 22000 m   -> 5 yuan
  * 22000 m <= d <= 32000 m -> 6 yuan   (22000 m -> 6 yuan, 32000 m -> 6 yuan)
  * d > 32000 m             -> 6 yuan + 1 yuan per started 20 km
                               (32-52 km: 7 yuan, 52-72 km: 8 yuan, ...)
Fractional distances are rounded up (ceiling) in the extended tier.
"""
import math

BASE_FARE_YUAN = 3
EXTENDED_STEP_METERS = 20000
EXTENDED_THRESHOLD_METERS = 32000
EXTENDED_BASE_FARE_YUAN = 6

# Average travel time: 1.5 minutes per kilometer, 5 minutes per transfer.
MINUTES_PER_KILOMETER = 1.5
MINUTES_PER_TRANSFER = 5.0


def Sum_money(distance):
    """Return the fare in yuan for a travel distance given in meters.

    Raises:
        TypeError: if distance is not a number.
        ValueError: if distance is negative or NaN.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or distance < 0:
        raise ValueError("distance must be a non-negative number of meters")

    d = float(distance)
    if d <= 6000:
        return 3
    if d <= 12000:
        return 4
    if d < 22000:
        return 5
    if d <= EXTENDED_THRESHOLD_METERS:
        return 6
    extra_steps = math.ceil((d - EXTENDED_THRESHOLD_METERS) / EXTENDED_STEP_METERS)
    return EXTENDED_BASE_FARE_YUAN + int(extra_steps)


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: travel distance in meters.
        transfer_count: number of transfers.

    Returns:
        Estimated time in minutes (float).
    """
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    kilometers = distance / 1000.0
    return kilometers * MINUTES_PER_KILOMETER + transfer_count * MINUTES_PER_TRANSFER
