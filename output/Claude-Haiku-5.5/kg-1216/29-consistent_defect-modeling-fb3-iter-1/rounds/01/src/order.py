"""Order-to-rider assignment logic."""

import math

from globalvar import get_value


def find_best_rider_for_order(order):
    """Select the rider that should receive an order.

    The candidate set is restricted to riders with the fewest current
    (uncompleted) orders. Among those candidates the rider with the smallest
    Euclidean distance to the restaurant,
    sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2), is chosen.

    Args:
        order: Order to be assigned.

    Returns:
        Rider: The selected rider, or None if no riders exist.
    """
    riders = get_value("riders") or []
    if not riders:
        return None
    loads = {r.rider_id: len(r.active_orders()) for r in riders}
    min_load = min(loads.values())
    candidates = [r for r in riders if loads[r.rider_id] == min_load]
    rest_x, rest_y = order.restaurant_pos
    return min(
        candidates,
        key=lambda r: math.sqrt((r.x - rest_x) ** 2 + (r.y - rest_y) ** 2),
    )
