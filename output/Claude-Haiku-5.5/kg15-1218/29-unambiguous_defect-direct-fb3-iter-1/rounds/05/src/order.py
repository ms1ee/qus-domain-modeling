"""Order assignment: distance-first rider selection with load balancing."""

from typing import Optional

import globalvar
from rider import Rider

LOAD_PENALTY = 150


def manhattan(a, b) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point ``(x, y)``.
        b: Second point ``(x, y)``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def find_best_rider_for_order(order) -> Rider:
    """Select the most suitable rider for an order.

    The score of each rider is its distance to the restaurant access point
    plus a penalty for every order it already carries. This favours nearby
    riders while balancing the load.

    Args:
        order: The Order to be assigned.

    Returns:
        The chosen Rider.

    Raises:
        RuntimeError: If there are no riders in the system.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        raise RuntimeError("no riders available for assignment")

    def score(rider: Rider) -> int:
        distance = manhattan(rider.position, order.restaurant_access)
        return distance + len(rider.orders) * LOAD_PENALTY

    return min(riders, key=lambda r: (score(r), r.rider_id))


def assign_order(order) -> Rider:
    """Assign an order to the best rider and return that rider.

    Args:
        order: The Order to be assigned.

    Returns:
        The rider that received the order.
    """
    rider: Rider = find_best_rider_for_order(order)
    rider.orders.append(order)
    order.assign_to(rider.rider_id)
    return rider


def find_idle_rider() -> Optional[Rider]:
    """Return the first idle rider without orders, or None."""
    for rider in globalvar.get_value("riders") or []:
        if rider.state == 0 and not rider.orders:
            return rider
    return None
