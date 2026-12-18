"""Order assignment: rider selection and order lifecycle management."""

import logging

import globalvar
from constants import LOAD_PENALTY, MAX_ORDERS_PER_RIDER
from order_model import Order
from path_planner import PathPlanner
from rider import Rider  # noqa: F401  (used for type reference)

logger = logging.getLogger("dispatch.order")


def find_best_rider_for_order(order):
    """Select the most suitable rider for ``order``.

    Score = pickup distance (Manhattan, from the rider's current position to
    the restaurant) + ``LOAD_PENALTY`` per already-assigned order.  Riders at
    their order capacity are excluded.  Ties are broken by rider id.

    Args:
        order: The ``Order`` needing a rider.

    Returns:
        Rider | None: The chosen rider, or None if no rider has capacity.
    """
    max_orders = int(globalvar.get_value("max_orders_per_rider", MAX_ORDERS_PER_RIDER))
    penalty = int(globalvar.get_value("load_penalty", LOAD_PENALTY))
    best = None
    best_key = None
    for rider in globalvar.get_value("riders", []):
        if len(rider.orders) >= max_orders:
            continue
        pickup_distance = PathPlanner.distance(rider.position, order.restaurant_pos)
        score = pickup_distance + penalty * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns, cancels and reports on orders."""

    @staticmethod
    def _store():
        """Return the global list of all orders, creating it if needed."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        return orders

    def create_order(self, restaurant_pos, customer_pos, start_time=None):
        """Create and register a new order.

        Args:
            restaurant_pos: ``(x, y)`` restaurant coordinates (0-800).
            customer_pos: ``(x, y)`` customer coordinates (0-800).
            start_time: Optional tick; defaults to the current simulated time.

        Returns:
            Order: The newly created order.
        """
        if start_time is None:
            start_time = int(globalvar.get_value("simulated_time", 0))
        order = Order(restaurant_pos, customer_pos, start_time)
        self._store().append(order)
        logger.info("Created order %d", order.id)
        return order

    def assign_order(self, order):
        """Assign ``order`` to the best available rider.

        Args:
            order: Order to assign.

        Returns:
            Rider | None: The rider that accepted the order, or None.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def cancel_order(self, order):
        """Cancel an order that could not be assigned or must be dropped."""
        order.cancel()
        logger.info("Order %d cancelled", order.id)

    def all_orders(self):
        """Return every order ever created, in creation order."""
        return list(self._store())

    def active_orders(self):
        """Return orders that are neither completed nor cancelled."""
        return [o for o in self._store() if o.is_active()]

    def completed_orders(self):
        """Return completed orders."""
        return [o for o in self._store() if o.status == Order.COMPLETED]


def find_best_rider_for_order_wrapper(order):
    """Alias kept for readability in callers; delegates to the main finder."""
    return find_best_rider_for_order(order)
