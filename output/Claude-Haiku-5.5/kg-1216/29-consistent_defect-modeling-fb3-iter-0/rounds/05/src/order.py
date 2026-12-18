"""Order dispatch: best-rider selection and order assignment."""

import logging
import math
from typing import List, Optional

import globalvar
from order_model import STATUS_PENDING, Order, validate_coordinates
from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Choose the best rider for ``order``.

    The rider with the fewest active orders always wins. Ties are broken by
    the Euclidean distance ``sqrt((rider_x - rest_x)^2 + (rider_y - rest_y)^2)``
    from the rider to the restaurant, then by rider id.

    Args:
        order: The order needing a rider.

    Returns:
        The chosen ``Rider``, or ``None`` if no rider exists.
    """
    riders = globalvar.get_value("riders") or []
    best: Optional[Rider] = None
    best_key = None
    rest_x, rest_y = order.res_pos
    for rider in riders:
        load = len(rider.active_orders())
        distance = math.sqrt((rider.x - rest_x) ** 2 + (rider.y - rest_y) ** 2)
        key = (load, distance, rider.rider_id)
        if best_key is None or key < best_key:
            best_key = key
            best = rider
    return best


class OrderManager:
    """Creates, stores, assigns and queries orders.

    Orders are kept in the global ``"orders"`` list as the delivery history.
    """

    @staticmethod
    def _store() -> List[Order]:
        """Return the global order list, creating it when missing."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        return orders

    @property
    def all_orders(self) -> List[Order]:
        """All orders ever created, in creation order."""
        return list(self._store())

    def create_order(
        self, restaurant_x: int, restaurant_y: int, customer_x: int, customer_y: int
    ) -> Order:
        """Validate coordinates and create a pending order.

        Args:
            restaurant_x: Restaurant x coordinate.
            restaurant_y: Restaurant y coordinate.
            customer_x: Customer x coordinate.
            customer_y: Customer y coordinate.

        Returns:
            The new ``Order`` (status ``pending``).

        Raises:
            ValueError: If any coordinate is invalid.
        """
        rx, ry, cx, cy = validate_coordinates(
            [restaurant_x, restaurant_y, customer_x, customer_y]
        )
        order = Order((rx, ry), (cx, cy))
        self._store().append(order)
        logger.info("Created order %d: %s", order.id, order.coordinates)
        return order

    def pending_orders(self) -> List[Order]:
        """Return orders that have not yet been assigned to a rider."""
        return [o for o in self._store() if o.status == STATUS_PENDING]

    def assign_order(self, order: Order, tick: int) -> Optional[Rider]:
        """Assign ``order`` to the best rider.

        Appends the order to the rider's order list, binds the order to the
        rider, and lets the rider accept it (logging ``accepted_order``).

        Args:
            order: Order to assign.
            tick: Current simulation tick.

        Returns:
            The rider that received the order, or ``None`` if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("No rider available for order %d", order.id)
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id, tick)
        rider.sync_orders(tick)
        logger.info("Assigned order %d to rider %d", order.id, rider.rider_id)
        return rider
