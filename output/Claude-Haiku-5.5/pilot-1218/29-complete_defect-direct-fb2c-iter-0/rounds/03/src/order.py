"""Order assignment: closest-rider selection with load balancing."""

import logging

import globalvar
from config import get_setting
from order_model import Order
from path_planner import manhattan

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Choose the rider that should serve an order.

    The cost of a rider is its Manhattan distance to the restaurant plus a
    load penalty for each order already assigned to it. Riders with the same
    cost are ordered by ID for determinism.

    Args:
        order (Order): The order to be assigned.

    Returns:
        Rider | None: The best rider, or None if no rider exists.
    """
    riders = list(globalvar.get_value("riders", []) or [])
    if not riders:
        return None
    penalty = get_setting("load_penalty")

    def cost(rider):
        distance = manhattan(rider.position, order.res_pos)
        load = len(rider.orders)
        return (distance + load * penalty, rider.rider_id)

    return min(riders, key=cost)


class OrderManager:
    """Creates, dispatches and tracks orders."""

    def create_order(self, restaurant, customer):
        """Create and register a new order.

        Args:
            restaurant (sequence[int, int]): Restaurant coordinates.
            customer (sequence[int, int]): Customer coordinates.

        Returns:
            Order: The newly created order (not yet assigned).
        """
        return Order(restaurant, customer)

    def dispatch(self, order):
        """Assign an order to the best available rider.

        Args:
            order (Order): Order to dispatch.

        Returns:
            Rider | None: The rider that accepted the order, or None.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        return rider

    def create_and_dispatch(self, restaurant, customer):
        """Create an order and dispatch it, rolling back if no rider is available.

        Args:
            restaurant (sequence[int, int]): Restaurant coordinates.
            customer (sequence[int, int]): Customer coordinates.

        Returns:
            tuple[Order, Rider]: The dispatched order and its rider.

        Raises:
            RuntimeError: If no rider is available to take the order.
        """
        order = self.create_order(restaurant, customer)
        try:
            rider = self.dispatch(order)
        except Exception:
            order.unregister()
            raise
        if rider is None:
            order.unregister()
            raise RuntimeError(
                "no rider available (funds {}, recruit threshold {})".format(
                    globalvar.get_value("funds", 0), get_setting("recruit_threshold")
                )
            )
        return order, rider

    def active_orders(self):
        """Return the list of orders that are not yet completed."""
        return list(globalvar.get_value("orders", []) or [])

    def completed_orders(self):
        """Return summaries of completed orders (most recent last)."""
        return list(globalvar.get_value("order_history", []) or [])
