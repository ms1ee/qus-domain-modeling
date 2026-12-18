"""Beijing Subway fare calculation and travel time estimation."""

import math
from dataclasses import dataclass

BASE_LIMIT_KM = 32          # top of the distance-based fare table
EXTENSION_STEP_KM = 20      # every started 20 km beyond the base limit ...
EXTENSION_STEP_FARE = 1     # ... adds 1 yuan


class FareInputError(TypeError, ValueError):
    """Raised for invalid fare input (non-numeric, negative or non-finite distance).

    Derives from both TypeError and ValueError so callers can catch either.
    """


@dataclass(frozen=True)
class FareRule:
    """One distance band of the fare table.

    Bands are half-open: min_distance_km is included, max_distance_km is excluded.
    """
    min_distance_km: float
    max_distance_km: float
    fare_yuan: int


@dataclass(frozen=True)
class Fare:
    """A computed fare amount in yuan."""
    amount_yuan: int


# Progressive fare table, applied to distances rounded up to whole kilometers.
FARE_RULES = (
    FareRule(0.0, 6.0, 3),
    FareRule(6.0, 12.0, 4),
    FareRule(12.0, 22.0, 5),
    FareRule(22.0, 32.0, 6),
)


def Sum_money(distance):
    """Calculate the subway fare for a travel distance.

    Args:
        distance: Travelled distance in meters (int or float, non-negative).

    Returns:
        int: Fare in yuan. Fractional kilometers are rounded up (ceiling rounding).
             Each band starts at its lower bound (6, 12, 22, 32 km). Beyond 32 km,
             one extra yuan is added for every started 20 km.

    Raises:
        FareInputError: If distance is not a real number, is negative or not finite.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise FareInputError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise FareInputError("distance must be finite")
    if distance < 0:
        raise FareInputError("distance must not be negative")

    km = math.ceil(distance / 1000.0)  # ceiling rounding of fractional kilometers
    for rule in FARE_RULES:
        if rule.min_distance_km <= km < rule.max_distance_km:
            return rule.fare_yuan

    # km >= 32: base fare 6 yuan, plus 1 yuan for each started 20 km from the 32 km mark.
    started_steps = (km - BASE_LIMIT_KM) // EXTENSION_STEP_KM + 1
    return FARE_RULES[-1].fare_yuan + started_steps * EXTENSION_STEP_FARE


class FareCalculator:
    """Object-oriented wrapper around Sum_money with the rounding policy exposed."""

    def __init__(self):
        self.rounding_mode = "ceil"

    def calculate(self, distance):
        """Return a Fare object for the given distance in meters."""
        return Fare(amount_yuan=Sum_money(distance))


AVERAGE_SPEED_KMH = 35.0      # average operating speed of the network
BOARDING_MINUTES = 2.0        # fixed time for boarding and platform access
TRANSFER_MINUTES = 5.0        # time penalty per line change


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line changes.

    Returns:
        float: Estimated travel time in minutes, rounded to two decimals.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance < 0:
        raise ValueError("distance must be a non-negative number of meters")
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")

    travel_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = BOARDING_MINUTES + travel_minutes + transfer_count * TRANSFER_MINUTES
    return round(total, 2)
