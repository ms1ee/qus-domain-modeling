"""Order assignment and settlement logic.

Assignment is distance-first: the rider with the smallest score is chosen,
where score = distance to the restaurant + load penalty per held order.
This favours the closest rider while balancing the workload.
"""

import logging

import config
import globalvar
from order_model import Order
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.order")


def find_best_rider_for_order(order):
    """Return the best rider for ``order``, or None if no rider has capacity.

    Riders already holding ``max_orders_per_rider`` orders are excluded. The
    score is the Manhattan distance from the rider's current position to the
    restaurant plus ``load_penalty`` per already-assigned order. Ties are
    broken by the lower rider ID.

    Args:
        order: Order object with a ``res_pos`` attribute.

    Returns:
        The selected Rider, or None when no rider is available.
    """
    riders = globalvar.get_value("riders") or []
    max_orders = int(config.PARAMS["max_orders_per_rider"])
    penalty = int(config.PARAMS["load_penalty"])

    best = None
    best_score = None
    for rider in riders:
        if len(rider.orders) >= max_orders:
            continue
        distance = PathPlanner.manhattan(rider.position, order.res_pos)
        score = distance + penalty * len(rider.orders)
        if (
            best is None
            or score < best_score
            or (score == best_score and rider.rider_id < best.rider_id)
        ):
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates, assigns and settles orders."""

    @staticmethod
    def all_orders():
        """Return the list of all orders."""
        return globalvar.get_value("orders") or []

    def create_order(self, res_pos, cus_pos):
        """Create an order from raw coordinates and register it.

        Returns:
            The new Order object.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        logger.info("Order %d created (distance %d).", order.id, order.distance)
        return order

    def assign(self, order):
        """Assign ``order`` to the best available rider.

        If no rider has capacity the order stays pending.

        Returns:
            The rider the order was assigned to, or None.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            order.status = "pending"
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %d assigned to rider %d.", order.id, rider.rider_id)
        return rider

    def pending_orders(self):
        """Return orders that have not yet been assigned."""
        return [order for order in self.all_orders() if order.status == "pending"]

    def assign_pending(self):
        """Try to assign every pending order.

        Returns:
            List of ``(order, rider)`` pairs for orders assigned in this call.
        """
        assigned = []
        for order in self.pending_orders():
            rider = self.assign(order)
            if rider is not None:
                assigned.append((order, rider))
        return assigned

    @staticmethod
    def settle(order):
        """Record a completed order and return its net funds change.

        Net change = delivery fee minus an operating cost proportional to the
        route distance.
        """
        fee = int(config.PARAMS["delivery_fee"])
        divisor = max(1, int(config.PARAMS["distance_cost_divisor"]))
        cost = order.distance // divisor
        globalvar.get_value("completed_orders").append(order)
        return fee - cost
