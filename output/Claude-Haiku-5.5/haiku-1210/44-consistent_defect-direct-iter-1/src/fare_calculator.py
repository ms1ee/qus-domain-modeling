"""Beijing Subway fare calculation and travel-time estimation.

Fare table (distance in meters, after rounding fractional meters up):

* ``m <= 6000``                      -> 3 yuan
* ``6000 < m <= 12000``  (6-12 km)   -> 4 yuan
* ``12000 < m < 22000``  (12-22 km)  -> 5 yuan
* ``22000 <= m <= 32000`` (22-32 km) -> 6 yuan
* ``m > 32000``: 7 yuan, plus 1 yuan for every further 20 km
  (32-52 km: 7 yuan, 52-72 km: 8 yuan, ...). The step boundaries are
  left-closed, so 52000 m is priced at 8 yuan.

The boundary values listed in the PRD (6 km -> 3, 12 km -> 4, 22 km -> 6,
32 km -> 6) are reproduced exactly by this table.
"""

import math

from errors import FareError

BASE_FARE_YUAN = 3
EXTENDED_START_METERS = 32000
EXTENDED_STEP_METERS = 20000
MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def Sum_money(distance):
    """Return the fare in yuan for a trip of ``distance`` meters.

    Args:
        distance: Travel distance in meters. Fractional values are rounded up
            (ceiling) to the next whole meter before the fare is looked up.

    Returns:
        int: The fare in yuan.

    Raises:
        FareError: If ``distance`` is not a finite, non-negative number.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise FareError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise FareError("distance must be a finite number")
    if distance < 0:
        raise FareError("distance must not be negative")

    meters = math.ceil(distance)
    if meters <= 6000:
        return 3
    if meters <= 12000:
        return 4
    if meters < 22000:
        return 5
    if meters <= EXTENDED_START_METERS:
        return 6
    extra_steps = (meters - EXTENDED_START_METERS) // EXTENDED_STEP_METERS
    return 7 + extra_steps


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of line transfers.

    Returns:
        float: Estimated minutes (about 1.5 min per km plus 5 min per transfer).

    Raises:
        FareError: If the inputs are invalid.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise FareError("distance must be a number of meters")
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise FareError("transfer_count must be an integer")
    if distance < 0 or transfer_count < 0:
        raise FareError("distance and transfer_count must not be negative")
    return (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
