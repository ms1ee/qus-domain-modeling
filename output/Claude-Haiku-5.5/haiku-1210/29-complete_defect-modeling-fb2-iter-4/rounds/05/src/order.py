"""Order management: creation, assignment and nearest-rider selection."""

import logging

import globalvar
from order_model import Order
from config import LOAD_PENALTY

logger = logging.getLogger("dispatch.order")

_OPEN_STATUSES = ("created", "pending")


def _riders():
    """Return the global rider list (empty list if not initialised)."""
    return globalvar.get_value("riders") or []


def find_best_rider_for_order(order):
    """Find the best rider for an order.

    Strategy: distance first (Manhattan distance from the rider's current
    position to the restaurant). A load penalty is added per already-assigned
    order so that work is balanced between riders. Ties go to the lower id.

    Args:
        order: The :class:`Order` to be assigned.

    Returns:
        The chosen :class:`Rider`, or None if no riders exist.
    """
    best = None
    best_key = None
    for rider in _riders():
        distance = (abs(rider.x - order.restaurant_x)
                    + abs(rider.y - order.restaurant_y))
        key = (distance + LOAD_PENALTY * len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and tracks orders."""

    @property
    def orders(self):
        """The global list of all orders ever created."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        return orders

    def create_order(self, res_pos, cus_pos):
        """Create and register a new order.

        Args:
            res_pos: ``[x, y]`` restaurant position (0-800).
            cus_pos: ``[x, y]`` customer position (0-800).

        Returns:
            The created :class:`Order`.

        Raises:
            ValueError: On invalid input.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        logger.info("created order %s", order.id)
        return order

    def pending_orders(self):
        """Return orders waiting for assignment."""
        return [o for o in self.orders if o.status in _OPEN_STATUSES]

    def assign_order(self, order):
        """Assign an order to the nearest suitable rider.

        Args:
            order: Order to assign.

        Returns:
            The assigned :class:`Rider`, or None if no rider is available
            (the order is then marked "pending").

        Raises:
            ValueError: If the order is already in progress or completed.
        """
        if order.status not in _OPEN_STATUSES:
            raise ValueError(f"order {order.id} cannot be assigned "
                             f"(status {order.status})")
        rider = find_best_rider_for_order(order)
        if rider is None:
            order.status = "pending"
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("order %s assigned to rider %s", order.id, rider.rider_id)
        return rider
