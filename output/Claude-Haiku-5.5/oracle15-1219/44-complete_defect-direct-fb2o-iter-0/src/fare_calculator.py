"""Fare and estimated travel-time calculation for Beijing Subway trips."""

import math

# Distance tiers as (inclusive upper bound in whole kilometers, fare in yuan),
# per PRD section 2.3 and section 4.2:
#   0-6 km: 3 yuan (base fare), 6-12 km: 4 yuan,
#   12-22 km: 5 yuan, 22-32 km: 6 yuan.
FARE_TIERS = (
    (6, 3),
    (12, 4),
    (22, 5),
    (32, 6),
)
# Minimum fare charged for any trip, including a zero-length trip.
BASE_FARE = FARE_TIERS[0][1]
# Beyond 32 km, one extra yuan is added for every full 20 km travelled past 32 km.
EXTENDED_STEP_KM = 20
EXTENDED_STEP_FARE = 1

AVERAGE_SPEED_KMH = 35.0      # average in-service speed including stops
TRANSFER_TIME_MIN = 4.0       # walking and waiting time per transfer
BOARDING_TIME_MIN = 2.0       # initial boarding time


class FareInputError(TypeError, ValueError):
    """Invalid distance passed to a fare function.

    Subclasses both TypeError (wrong type) and ValueError (invalid value) so
    callers may catch either.
    """


def Sum_money(distance):
    """Compute the subway fare for a trip distance.

    The distance is rounded up to whole kilometers (ceiling rounding), and the
    fare tier is selected with inclusive upper bounds. Beyond 32 km, one extra
    yuan is added for every full 20 km travelled past 32 km.

    Args:
        distance: Travelled distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        FareInputError: If distance is not a finite, non-negative number.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise FareInputError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise FareInputError("distance must be a finite number")
    if distance < 0:
        raise FareInputError("distance must be non-negative")

    km = math.ceil(distance / 1000)
    for upper_km, fare in FARE_TIERS:
        if km <= upper_km:
            return fare
    base_km, base_fare = FARE_TIERS[-1]
    extra_steps = (km - base_km) // EXTENDED_STEP_KM
    return base_fare + extra_steps * EXTENDED_STEP_FARE


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time of a trip in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        float: Estimated travel time in minutes, rounded to one decimal place.

    Raises:
        ValueError: If distance or transfer_count is negative.
    """
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer count must be non-negative")
    travel = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = BOARDING_TIME_MIN + travel + transfer_count * TRANSFER_TIME_MIN
    return round(total, 1)
