"""Order creation, rider assignment and order bookkeeping."""

import logging
import math

import globalvar
from order_model import Order
from path_planner import PathPlanner, manhattan
from system import SystemManager

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Select the most suitable rider for ``order`` (distance-first).

    Strategy:
        1. Among riders that still have spare capacity (fewer active orders
           than ``max_orders_per_rider``), choose the one nearest to the
           restaurant. Ties are broken by fewer orders, then by rider id.
        2. If every rider is at capacity, recruit a new rider when funds
           allow (or when the rider list is empty, regardless of funds).
        3. If recruitment is not possible, fall back to the nearest rider.

    Args:
        order: The Order to be assigned.

    Returns:
        The Rider that should receive the order.

    Raises:
        RuntimeError: If no rider can be obtained.
    """
    manager = SystemManager()
    riders = manager.riders
    if not riders:
        rider = manager.recruit_rider(force=True)
        if rider is None:
            raise RuntimeError("Unable to recruit a rider")
        return rider

    max_load = globalvar.get_value("max_orders_per_rider", 2)

    def key(rider):
        """Return the distance-first sort key of ``rider`` for ``order``."""
        distance = manhattan(rider.position, order.res_pos)
        return (distance, len(rider.orders), rider.rider_id)

    available = [r for r in riders if len(r.orders) < max_load]
    if available:
        return min(available, key=key)

    new_rider = manager.recruit_rider()
    if new_rider is not None:
        logger.info("Recruited rider %d; all riders at capacity", new_rider.rider_id)
        return new_rider
    return min(riders, key=key)


class OrderManager:
    """Create, dispatch and query orders."""

    def __init__(self):
        """Create the manager with its own path planner."""
        self._planner = PathPlanner()

    @property
    def orders(self):
        """Return the list of all orders."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        return orders

    def create_order(self, coords):
        """Create an order from four integers ``[rx, ry, cx, cy]``.

        Args:
            coords: Sequence of four integers in the range 0-800.

        Returns:
            The newly created Order (also stored in the order list).
        """
        if len(coords) != 4:
            raise ValueError("An order needs exactly four coordinates")
        order = Order(list(coords[:2]), list(coords[2:]))
        self.orders.append(order)
        logger.info("Order %d created", order.id)
        return order

    def assign_order(self, order, rider):
        """Bind ``order`` to ``rider`` by updating both objects."""
        order.assign_to(rider.rider_id)
        rider.orders.append(order)

    def preview_route(self, rider, order):
        """Compute the route from the rider through the restaurant to the customer.

        Returns:
            Tuple ``(route_points, eta_ticks)``. ``route_points`` starts at the
            rider position. ``eta_ticks`` ignores the rider's current queue.
        """
        start = rider.position
        leg1 = self._planner.plan(start, order.res_pos)
        leg2 = self._planner.plan(order.res_pos, order.cus_pos)
        route = [start] + leg1 + leg2
        eta = math.ceil((len(leg1) + len(leg2)) / rider.speed) if rider.speed else 0
        return route, eta

    def create_and_dispatch(self, coords):
        """Create an order, choose a rider and assign the order.

        Args:
            coords: Four integers ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            Dict with keys order, rider, new_rider, restaurant, customer,
            route and eta_ticks.
        """
        order = self.create_order(coords)
        previous_ids = {r.rider_id for r in SystemManager().riders}
        rider = find_best_rider_for_order(order)
        new_rider = rider.rider_id not in previous_ids
        self.assign_order(order, rider)
        route, eta = self.preview_route(rider, order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return {
            "order": order,
            "rider": rider,
            "new_rider": new_rider,
            "restaurant": order.res_pos,
            "customer": order.cus_pos,
            "route": route,
            "eta_ticks": eta,
        }
