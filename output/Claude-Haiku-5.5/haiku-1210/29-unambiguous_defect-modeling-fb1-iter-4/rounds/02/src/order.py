"""Order management: creation, rider assignment and completion tracking."""

import logging
from typing import TYPE_CHECKING, List, Optional, Sequence

import globalvar
from order_model import COMPLETED, Order

if TYPE_CHECKING:
    from rider import Rider

logger = logging.getLogger(__name__)

LOAD_PENALTY = 200


def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Select the nearest available rider for an order (distance-first).

    Idle riders (state 0 with no assigned orders) are preferred. Distance is
    measured from each rider's current position to the restaurant. Only when
    no idle rider exists are busy riders considered, with a load penalty per
    already-assigned order to balance the load. Ties are broken by lower
    rider id.

    Args:
        order: The order to be assigned.

    Returns:
        The best rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None

    idle = [r for r in riders if not r.orders and r.state == 0]
    candidates = idle if idle else riders

    best_rider = None
    best_key = None
    for rider in candidates:
        distance = manhattan((rider.x, rider.y), order.restaurant)
        score = distance + (LOAD_PENALTY * len(rider.orders) if not idle else 0)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best_key = key
            best_rider = rider
    return best_rider


class OrderManager:
    """Create, assign, complete and track orders.

    Attributes:
        order_counter: Number of orders created by this manager.
    """

    def __init__(self) -> None:
        """Create an order manager backed by the global order list."""
        self.order_counter = 0
        if globalvar.get_value("orders") is None:
            globalvar.set_value("orders", [])

    @property
    def _orders(self) -> List[Order]:
        """The shared list of all orders."""
        return globalvar.get_value("orders")

    def create_order(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> Order:
        """Create a new order and register it.

        Args:
            res_pos: ``[restaurant_x, restaurant_y]``.
            cus_pos: ``[customer_x, customer_y]``.

        Returns:
            The newly created order.
        """
        order = Order(res_pos, cus_pos)
        self.order_counter += 1
        self._orders.append(order)
        logger.info("created order %d", order.id)
        return order

    def remove_order(self, order: Order) -> None:
        """Remove an order that could not be assigned.

        Args:
            order: Order to remove from the registry.
        """
        if order in self._orders:
            self._orders.remove(order)

    def assign_order(self, order: Order, rider: "Rider") -> None:
        """Assign ``order`` to ``rider`` by appending it to the rider's list.

        Args:
            order: Order to assign.
            rider: Target rider.
        """
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("order %d assigned to rider %d", order.id, rider.rider_id)

    def assign_best(self, order: Order) -> Optional["Rider"]:
        """Find the best rider for ``order`` and assign it.

        Args:
            order: Order to assign.

        Returns:
            The rider that received the order, or None if none is available.
        """
        rider = find_best_rider_for_order(order)
        if rider is not None:
            self.assign_order(order, rider)
        return rider

    def all_orders(self) -> List[Order]:
        """Return a copy of all orders, in creation order."""
        return list(self._orders)

    def completed_orders(self) -> List[Order]:
        """Return all completed orders."""
        return [o for o in self._orders if o.status == COMPLETED]

    def active_orders(self) -> List[Order]:
        """Return all orders that are not yet completed."""
        return [o for o in self._orders if o.status != COMPLETED]
