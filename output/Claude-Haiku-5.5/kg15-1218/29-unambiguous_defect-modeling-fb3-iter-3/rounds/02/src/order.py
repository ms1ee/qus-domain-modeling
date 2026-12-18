"""Order assignment: selects the best rider for a new order.

The strategy is distance-first. The score of a rider is the Manhattan
distance to the restaurant plus a load penalty per order already held, which
spreads work among riders. Riders at the per-rider order limit are skipped.
"""

import globalvar
from grid_map import manhattan

MAX_ORDERS_PER_RIDER = 3
LOAD_PENALTY = 150


def find_best_rider_for_order(order):
    """Select the best rider to serve an order.

    Args:
        order: The ``Order`` to assign. Its ``res_pos`` is used as the pickup.

    Returns:
        The selected ``Rider``, or ``None`` if no rider can take the order.
    """
    riders = globalvar.get_value("riders") or []
    best = None
    best_key = None
    for rider in riders:
        if len(rider.orders) >= MAX_ORDERS_PER_RIDER:
            continue
        distance = manhattan(rider.position, order.res_pos)
        score = distance + LOAD_PENALTY * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best
