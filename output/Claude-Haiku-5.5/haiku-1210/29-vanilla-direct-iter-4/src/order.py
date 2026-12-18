"""Order management: creation, nearest-rider assignment and ETA estimation."""

import logging
import math
from typing import List, Optional

import globalvar
from order_model import Order, PENDING
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.order")


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Return the rider closest to the order's restaurant.

    The distance is Euclidean: ``sqrt((rx - res_x)^2 + (ry - res_y)^2)``.
    Ties are broken by the smaller number of assigned orders (load balancing),
    then by rider id.

    Args:
        order: The order to assign.

    Returns:
        The best Rider, or None when no riders exist.
    """
    riders = globalvar.get_value("riders", []) or []
    res_x, res_y = order.res_pos
    best = None
    best_key = None
    for rider in riders:
        distance = math.sqrt((rider.x - res_x) ** 2 + (rider.y - res_y) ** 2)
        key = (distance, len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and tracks orders."""

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create a new pending order and store it in the global order list.

        Args:
            res_pos: ``(restaurant_x, restaurant_y)``.
            cus_pos: ``(customer_x, customer_y)``.

        Returns:
            The created Order.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        return order

    @staticmethod
    def pending_orders() -> List[Order]:
        """Return all orders that have not been assigned yet."""
        return [o for o in globalvar.get_value("orders", []) if o.status == PENDING]

    def pending_count(self) -> int:
        """Return the number of unassigned orders."""
        return len(self.pending_orders())

    def assign_order(self, order: Order):
        """Assign ``order`` to the closest rider.

        Appends the order to ``rider.orders``; the rider starts the pickup on
        its next tick.

        Returns:
            The rider the order was assigned to, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("No rider available for order %d", order.id)
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def estimate_ticks(self, rider, order: Order) -> int:
        """Estimate the ticks until ``order`` is delivered by ``rider``.

        Accounts for orders queued ahead of it on the rider's list.

        Returns:
            Estimated number of ticks (at least 0).
        """
        speed = max(1, rider.speed)
        pos = rider.position
        total = 0
        for queued in rider.orders:
            if queued is order:
                break
            route = PathPlanner.plan_order_route(pos, queued.res_pos, queued.cus_pos)
            total += PathPlanner.route_length(pos, route)
            pos = queued.cus_pos
        route = PathPlanner.plan_order_route(pos, order.res_pos, order.cus_pos)
        total += PathPlanner.route_length(pos, route)
        return int(math.ceil(total / speed))
