"""Order management: creation, rider selection and assignment.

Assignment strategy: the closest rider wins. A load penalty is added per
already-assigned order so that busy riders are not overloaded, providing
competitive load balancing among riders.
"""

import logging
from typing import Optional

import globalvar
from order_model import Order
from rider import Rider

logger = logging.getLogger(__name__)

LOAD_WEIGHT = 300  # distance-equivalent penalty per queued order


def create_order(res_pos, cus_pos) -> Order:
    """Create an order and register it in the global order list.

    Args:
        res_pos: [restaurant_x, restaurant_y].
        cus_pos: [customer_x, customer_y].

    Returns:
        The newly created Order.
    """
    order = Order(res_pos, cus_pos)
    globalvar.get_value("orders").append(order)
    return order


def find_best_rider_for_order(order) -> Optional[Rider]:
    """Select the best rider for ``order``.

    The score of each rider is the Manhattan distance from the rider to the
    restaurant plus ``LOAD_WEIGHT`` times the number of orders the rider
    already carries. The lowest score wins; ties go to the lower rider ID.

    Args:
        order: The order to be assigned.

    Returns:
        The chosen Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders", []) or []
    best = None
    best_score = None
    for rider in riders:
        distance = abs(rider.x - order.restaurant_x) + abs(rider.y - order.restaurant_y)
        score = distance + LOAD_WEIGHT * len(rider.orders)
        if (best is None or score < best_score or
                (score == best_score and rider.rider_id < best.rider_id)):
            best = rider
            best_score = score
    return best


def assign_order(order) -> Optional[Rider]:
    """Assign ``order`` to the best rider.

    The order is appended to ``rider.orders``, the order records the rider
    ID, and the rider is notified so it can start its route.

    Args:
        order: The order to assign.

    Returns:
        The rider the order was assigned to, or None if no rider is available.
    """
    rider = find_best_rider_for_order(order)
    if rider is None:
        logger.warning("No rider available for order %d", order.id)
        return None
    rider.orders.append(order)
    order.assign_to(rider.rider_id)
    rider.on_order_assigned(order)
    logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
    return rider
