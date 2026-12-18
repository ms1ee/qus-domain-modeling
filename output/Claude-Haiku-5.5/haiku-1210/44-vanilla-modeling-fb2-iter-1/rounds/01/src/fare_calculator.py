"""Beijing Subway fare calculation based on travelled distance."""

import math
from dataclasses import dataclass

MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


@dataclass(frozen=True)
class FareRule:
    """One fare tier.

    Attributes:
        lower_bound_km: Inclusive lower bound of the tier in kilometers.
        upper_bound_km: Exclusive upper bound of the tier (math.inf for open-ended).
        fare_yuan: Fare charged at the start of the tier.
        increment_km: Length of each extended step (0 for flat tiers).
            Every full step beyond the lower bound adds one yuan.
    """

    lower_bound_km: float
    upper_bound_km: float
    fare_yuan: int
    increment_km: float


# Beijing Subway fare structure. Intervals are left-closed, right-open,
# so boundary values belong to the next higher tier.
FARE_RULES = (
    FareRule(0, 6, 3, 0),
    FareRule(6, 12, 4, 0),
    FareRule(12, 22, 5, 0),
    FareRule(22, 32, 6, 0),
    FareRule(32, math.inf, 7, 20),
)


class FareCalculator:
    """Maps distances to fares using a list of FareRule objects."""

    BOUNDARY_RULE = (
        "left-closed, right-open intervals; fractional meters rounded up before tier lookup"
    )

    def __init__(self, rules=FARE_RULES):
        self.rules = tuple(sorted(rules, key=lambda r: r.lower_bound_km))
        self.boundary_rule = self.BOUNDARY_RULE

    def fare_for_km(self, km):
        """Return the fare for a distance in kilometers.

        Args:
            km: Non-negative distance in kilometers.

        Returns:
            int: Fare in yuan.

        Raises:
            ValueError: If no rule covers the given distance.
        """
        for rule in self.rules:
            if rule.lower_bound_km <= km < rule.upper_bound_km:
                if rule.increment_km > 0:
                    # Full 20 km steps beyond the lower bound each add one yuan.
                    steps = int(math.floor((km - rule.lower_bound_km) / rule.increment_km))
                    return rule.fare_yuan + steps
                return rule.fare_yuan
        raise ValueError(f"No fare rule covers {km} km")

    def calculate(self, distance_meters):
        """Calculate the fare for a distance in meters.

        Fractional meters are rounded up (ceiling) before tier lookup, and
        tier boundaries are applied with left-closed, right-open intervals on
        the actual distance.

        Args:
            distance_meters: Travelled distance in meters.

        Returns:
            int: Fare in yuan.

        Raises:
            ValueError: If the distance is not a finite non-negative number.
        """
        if isinstance(distance_meters, bool) or not isinstance(distance_meters, (int, float)):
            raise ValueError("Distance must be a number of meters")
        if math.isnan(distance_meters) or math.isinf(distance_meters) or distance_meters < 0:
            raise ValueError("Distance must be a finite non-negative number of meters")
        rounded_meters = math.ceil(distance_meters)
        return self.fare_for_km(rounded_meters / 1000.0)


_DEFAULT_CALCULATOR = FareCalculator()


def Sum_money(distance):
    """Return the subway fare in yuan for a distance in meters.

    Examples:
        5999 m -> 3 yuan, 6000 m -> 4 yuan, 12000 m -> 5 yuan,
        22000 m -> 6 yuan, 32000 m -> 7 yuan, 52000 m -> 8 yuan.
    """
    return _DEFAULT_CALCULATOR.calculate(distance)


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers.

    Returns:
        float: Estimated minutes (about 1.5 min/km plus about 5 min per transfer).
    """
    if distance < 0 or transfer_count < 0:
        raise ValueError("Distance and transfer count must be non-negative")
    return (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
