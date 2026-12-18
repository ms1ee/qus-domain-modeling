"""Order management: creation, assignment and rider selection.

Rider selection follows the PRD: the rider with the fewest current active
orders is chosen first. Ties are broken by the Euclidean distance from the
rider to the restaurant, then by rider id. If no rider exists yet, one is
recruited automatically when funds allow.
"""

import logging
import math

import globalvar
from order_model import Order

logger = logging.getLogger("dispatch.order")


def euclidean_distance(first, second) -> float:
    """Return the Euclidean distance between two points.

    Args:
        first: ``(x, y)`` point.
        second: ``(x, y)`` point.

    Returns:
        Straight-line distance.
    """
    return math.sqrt((first[0] - second[0]) ** 2 + (first[1] - second[1]) ** 2)


def _recruit_for_empty_pool():
    """Recruit a rider when none exist and funds permit.

    Imported lazily because the system module depends on this module.

    Returns:
        The newly recruited rider, or None if recruitment was not possible.
    """
    from system import SystemManager

    return SystemManager().recruit_rider()


def find_best_rider_for_order(order):
    """Select the rider that should receive ``order``.

    Ranking: fewest active orders, then closest to the restaurant (Euclidean
    distance), then lowest rider id. When no riders exist, one is recruited
    if funds allow.

    Args:
        order: Order whose restaurant location drives the distance tie-break.

    Returns:
        The best :class:`rider.Rider`, or None if no rider is available.
    """
    riders = globalvar.get_value("riders")
    if not riders:
        recruited = _recruit_for_empty_pool()
        if recruited is None:
            return None
        riders = globalvar.get_value("riders")
    best = None
    best_key = None
    for rider in riders:
        key = (
            len(rider.active_orders()),
            euclidean_distance(rider.position, order.res_pos),
            rider.rider_id,
        )
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Create, track and assign orders using the global order lists."""

    @property
    def orders(self) -> list:
        """All orders ever created, in creation order."""
        return globalvar.get_value("orders")

    @property
    def pending(self) -> list:
        """Orders still waiting for a rider."""
        return globalvar.get_value("pending_orders")

    def create_order(self, restaurant, customer) -> Order:
        """Create an order and queue it as pending.

        Args:
            restaurant: Restaurant input ``(x, y)``.
            customer: Customer input ``(x, y)``.

        Returns:
            The newly created order.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        order = Order(restaurant, customer)
        self.orders.append(order)
        self.pending.append(order)
        logger.info("created order %s", order.id)
        return order

    def assign(self, order, rider) -> None:
        """Attach ``order`` to ``rider`` and remove it from the pending queue.

        Args:
            order: Order to assign.
            rider: Rider receiving the order.
        """
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        if order in self.pending:
            self.pending.remove(order)
        logger.info("assigned order %s to rider %s", order.id, rider.rider_id)

    def completed_orders(self) -> list:
        """Return all delivered orders.

        Returns:
            List of orders whose status is ``completed``.
        """
        return [order for order in self.orders if order.status == "completed"]
