"""Order dispatch: rider selection (distance-first) and assignment."""

import logging
from typing import List, Optional

import globalvar
from order_model import Order
from path_planner import PathPlanner
from rider import Rider

logger = logging.getLogger(__name__)

LOAD_PENALTY = 200  # distance-equivalent units added per queued order


def find_best_rider_for_order(order: Order) -> Rider:
    """Select the best rider for an order.

    The primary criterion is the closest rider (Manhattan distance to the
    restaurant). Riders already holding queued orders are penalised so that
    work is spread across the fleet. Ties are broken by rider id.

    Args:
        order: Order that needs a rider.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    best = None
    best_key = None
    for rider in riders:
        distance = PathPlanner.manhattan(rider.position, order.restaurant)
        key = (distance + LOAD_PENALTY * len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and tracks orders."""

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create an order and register it in the global order list.

        Args:
            res_pos: Restaurant position ``[x, y]``.
            cus_pos: Customer position ``[x, y]``.

        Returns:
            The created Order.

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        return order

    def assign_order(self, order: Order) -> Optional[Rider]:
        """Assign an order to the best available rider.

        Args:
            order: Order to assign.

        Returns:
            The rider that received the order, or None if no rider exists
            (in which case the order is cancelled).
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            order.cancel()
            logger.warning("No rider available for order %s", order.id)
            return None
        order.assign_to(rider.rider_id)
        order.distance = PathPlanner.path_distance(order.restaurant, order.customer)
        rider.orders.append(order)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return rider

    def active_orders(self) -> List[Order]:
        """Return orders that are assigned but not yet completed."""
        active_states = {"assigned", "picking_up", "delivering"}
        return [o for o in globalvar.get_value("orders") if o.status in active_states]

    def completed_orders(self) -> List[Order]:
        """Return orders that have been delivered."""
        return [o for o in globalvar.get_value("orders") if o.status == "completed"]

    def find_order(self, order_id: int) -> Optional[Order]:
        """Return the order with ``order_id`` or None."""
        for order in globalvar.get_value("orders"):
            if order.id == order_id:
                return order
        return None
