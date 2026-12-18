"""Fare and travel-time calculation for the Beijing Subway.

Fare structure (Beijing Subway official rule, upper bounds inclusive):
    0 - 6 km      : 3 yuan
    6 - 12 km     : 4 yuan
    12 - 22 km    : 5 yuan
    22 - 32 km    : 6 yuan
    over 32 km    : 6 yuan + 1 yuan for every further 20 km, using left-closed,
                    right-open tiers (32-52 km: 7 yuan, 52-72 km: 8 yuan, ...)

Distances are rounded UP to whole meters, and tier lookups in the base and
progressive tiers use whole kilometers (ceiling rounding).

Boundary values explicitly listed in the PRD that agree with this rule
(6000 m -> 3, 12000 m -> 4, 32000 m -> 6) are returned directly by the rule.
"""

import math


class FareInputError(TypeError, ValueError):
    """Invalid distance passed to the fare calculation.

    Subclasses both TypeError (wrong type) and ValueError (bad value), so callers
    may catch either.
    """


# (upper bound in km, inclusive, fare in yuan) for the base and progressive tiers.
BASE_FARE_TIERS = (
    (6, 3),
    (12, 4),
    (22, 5),
    (32, 6),
)

# Extended tier parameters.
EXTENSION_BASE_M = 32000
EXTENSION_BASE_FARE = 6
EXTENSION_STEP_M = 20000

# Exact boundary distances (meters) fixed by the fare structure.
BOUNDARY_FARES_M = {
    6000: 3,
    12000: 4,
    32000: 6,
}

# Tolerance used when comparing a distance with an exact boundary value.
BOUNDARY_TOLERANCE_M = 1e-9

# Travel-time model.
MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def Sum_money(distance):
    """Return the subway fare in yuan for a travel distance.

    Args:
        distance: travel distance in meters (int or float). Fractional distances
            are rounded up.

    Returns:
        int fare in yuan.

    Raises:
        FareInputError: if distance is not a number (also a TypeError and ValueError),
            negative, or NaN.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise FareInputError("distance must be a number of meters")
    if math.isnan(distance):
        raise FareInputError("distance must not be NaN")
    if distance < 0:
        raise FareInputError("distance must not be negative")

    # Exact boundary values follow the fare structure table.
    for boundary, fare in BOUNDARY_FARES_M.items():
        if abs(distance - boundary) <= BOUNDARY_TOLERANCE_M:
            return fare

    meters = math.ceil(distance)

    # Base and progressive tiers: ceiling rounding in kilometers.
    if meters <= EXTENSION_BASE_M:
        km = math.ceil(distance / 1000.0)
        for upper_km, fare in BASE_FARE_TIERS:
            if km <= upper_km:
                return fare
        return BASE_FARE_TIERS[-1][1]

    # Extended tier: left-closed, right-open steps of 20 km starting at 32 km.
    # 32001 m .. 51999 m -> 7 yuan, 52000 m .. 71999 m -> 8 yuan, ...
    steps = (meters - EXTENSION_BASE_M) // EXTENSION_STEP_M + 1
    return EXTENSION_BASE_FARE + steps


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: travel distance in meters.
        transfer_count: number of line transfers along the route.

    Returns:
        Estimated time in minutes (float, rounded to 2 decimals).
    """
    if distance < 0:
        raise ValueError("distance must not be negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    minutes = (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
    return round(minutes, 2)
