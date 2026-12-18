"""Order management: rider assignment, pending queue and route estimates."""

import logging

import globalvar
from order_model import Order
from path_planner import PathPlanner, Route, manhattan, route_length

logger = logging.getLogger("dispatch.order")

# Penalty (in map units) added per already-queued order to balance load.
LOAD_PENALTY = 200


def find_best_rider_for_order(order) -> "Rider":
    """Select the best rider for an order.

    The strategy is distance-first: the rider's Manhattan distance to the
    restaurant is used as the primary score, with a load penalty for each
    order the rider already carries. Ties are broken by rider id.

    Args:
        order: The Order that needs a rider.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    best = None
    best_key = None
    target = order.restaurant_pos
    for rider in riders:
        distance = manhattan((rider.x, rider.y), target)
        key = (distance + LOAD_PENALTY * len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


def estimate_order_route(rider, order) -> Route:
    """Estimate the continuous route rider -> restaurant -> customer.

    Queued orders already on the rider are not included in the estimate.

    Args:
        rider: The Rider that would serve the order.
        order: The Order to estimate.

    Returns:
        A Route whose waypoints start from the rider's current position
        (excluded) and whose estimated_ticks uses the rider's speed.
    """
    planner = PathPlanner()
    start = (rider.x, rider.y)
    to_pickup = planner.plan(start, order.restaurant_pos)
    to_customer = planner.plan(order.restaurant_pos, order.customer_pos)
    waypoints = list(to_pickup.waypoints) + list(to_customer.waypoints)
    distance = route_length(start, waypoints)
    return Route(
        waypoints=waypoints,
        total_distance=distance,
        estimated_ticks=PathPlanner.estimate_ticks(distance, rider.speed),
        straight=to_pickup.straight,
    )


class OrderManager:
    """Creates orders, keeps the pending queue and assigns riders."""

    def _orders(self) -> list:
        """Return the global list of all orders, creating it if needed."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        return orders

    def _pending(self) -> list:
        """Return the global pending order queue, creating it if needed."""
        pending = globalvar.get_value("pending_orders")
        if pending is None:
            pending = []
            globalvar.set_value("pending_orders", pending)
        return pending

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create and register a new order.

        Args:
            res_pos: [x, y] restaurant coordinates (0-800).
            cus_pos: [x, y] customer coordinates (0-800).

        Returns:
            The newly created Order (status "pending").

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        self._orders().append(order)
        self._pending().append(order)
        logger.info("Order %s created", order.id)
        return order

    def assign_pending(self) -> list:
        """Assign queued orders to the best available riders.

        Returns:
            A list of (Order, Rider) tuples for orders assigned in this call.
        """
        pending = self._pending()
        assigned = []
        for order in list(pending):
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            rider.orders.append(order)
            order.assign_to(rider.rider_id)
            pending.remove(order)
            assigned.append((order, rider))
            logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return assigned
