"""Order assignment: choose the best rider and dispatch orders to them."""

from typing import Optional

import globalvar
from rider import Rider


def manhattan_distance(a: tuple, b: tuple) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def find_best_rider_for_order(order) -> Optional[Rider]:
    """Select the rider that should receive ``order``.

    Selection key (ascending):
        1. Number of active orders (always prefer the least-loaded rider).
        2. Manhattan distance from the rider to the restaurant.
        3. Rider ID (deterministic tie-break).

    Args:
        order: The Order to be assigned.

    Returns:
        The chosen Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None

    def sort_key(rider: Rider):
        distance = manhattan_distance((rider.x, rider.y), order.res_pos)
        return (rider.active_order_count(), distance, rider.rider_id)

    return min(riders, key=sort_key)


def dispatch_order(order) -> Optional[Rider]:
    """Assign ``order`` to the best rider and attach it to that rider.

    The order is appended to ``rider.orders``; the rider's state changes
    on its next ``move()`` call.

    Args:
        order: The Order to be dispatched.

    Returns:
        The rider that received the order, or None if no rider is available.
    """
    rider = find_best_rider_for_order(order)
    if rider is None:
        return None
    rider.orders.append(order)
    order.assign_to(rider.rider_id)
    return rider
