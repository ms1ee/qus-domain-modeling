"""Beijing Subway fare calculation based on travelled distance."""

import math

# Speed and transfer time model used for estimated travel time.
MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def _ceil_km(meters: float) -> int:
    """Convert meters to whole kilometres, rounding fractional kilometres up."""
    # Round to 6 decimals first to avoid float artefacts such as 6000.0000001 -> 7.
    return int(math.ceil(round(meters / 1000.0, 6)))


def Sum_money(distance: float) -> int:
    """Calculate the subway fare for a travelled distance.

    Fare structure (distance rounded up to whole kilometres, boundary values
    follow the PRD examples):
        0-6 km     -> 3 yuan   (6 km itself is 3 yuan)
        6-12 km    -> 4 yuan   (12 km itself is 4 yuan)
        12-22 km   -> 5 yuan   (22 km itself enters the next tier)
        22-32 km   -> 6 yuan   (32 km itself is 6 yuan)
        over 32 km -> 6 yuan plus 1 yuan for every further 20 km
                      (32-52 km: 7 yuan, 52-72 km: 8 yuan)

    Args:
        distance: Travelled distance in meters.

    Returns:
        The fare in yuan.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative or NaN.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or distance < 0:
        raise ValueError("distance must be a non-negative number of meters")

    km = _ceil_km(distance)
    if km <= 6:
        return 3
    if km <= 12:
        return 4
    if km < 22:
        return 5
    if km <= 32:
        return 6
    return 6 + math.ceil((km - 32) / 20)


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate the travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line transfers.

    Returns:
        Estimated time in minutes (1.5 min per km plus 5 min per transfer).
    """
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    return (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
