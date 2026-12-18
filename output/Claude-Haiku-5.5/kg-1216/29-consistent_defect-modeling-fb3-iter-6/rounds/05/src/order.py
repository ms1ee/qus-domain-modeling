"""Order assignment: rider selection and dispatch."""

import logging
from typing import Optional

import globalvar
import system
from order_model import Order
from rider import Rider

logger = logging.getLogger(__name__)


def manhattan_distance(x1: int, y1: int, x2: int, y2: int) -> int:
    """Return the Manhattan distance between two points."""
    return abs(x1 - x2) + abs(y1 - y2)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the rider that should receive ``order``.

    Selection criteria, in priority order:
        1. Fewest currently active orders (load balancing).
        2. Closest to the restaurant by Manhattan distance.
        3. Lowest rider ID (deterministic tie-break).

    Args:
        order: The order to be assigned.

    Returns:
        The chosen Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None

    def sort_key(rider: Rider):
        return (
            len(rider.active_orders()),
            manhattan_distance(rider.x, rider.y, order.restaurant_x, order.restaurant_y),
            rider.rider_id,
        )

    return min(riders, key=sort_key)


def dispatch_order(order: Order) -> Optional[Rider]:
    """Register, possibly recruit for, and assign an order.

    Steps:
        1. Add the order to the global order list.
        2. Count pending orders and let the system recruit a rider if needed.
        3. Pick the best rider and attach the order to it.

    Args:
        order: Newly created order.

    Returns:
        The rider the order was assigned to, or None if assignment failed.
    """
    orders = globalvar.get_value("orders")
    if orders is None:
        orders = []
        globalvar.set_value("orders", orders)
    orders.append(order)

    pending = sum(1 for o in orders if o.status == "pending")
    system.maybe_recruit_rider(pending)

    rider = find_best_rider_for_order(order)
    if rider is None:
        order.status = "unassigned"
        logger.warning("Order %s could not be assigned: no riders available", order.id)
        return None

    order.assign_to(rider.rider_id)
    rider.orders.append(order)
    logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
    return rider
