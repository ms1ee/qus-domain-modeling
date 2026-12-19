"""Order creation, validation, rider assignment and order bookkeeping."""

import logging

import globalvar
from order_model import GRID_SIZE, Order

logger = logging.getLogger(__name__)

LOAD_PENALTY = 200


def find_best_rider_for_order(order):
    """Select the best rider for an order.

    Strategy: closest rider first. Each rider's score is its Manhattan
    distance to the restaurant plus a load penalty per queued order, which
    balances load across riders. Ties are broken by lower rider ID.

    Args:
        order: The Order to assign.

    Returns:
        The selected Rider, or None if no rider exists.
    """
    riders = globalvar.get_value("riders", []) or []
    best = None
    best_key = None
    for rider in riders:
        distance = abs(rider.x - order.res_pos[0]) + abs(rider.y - order.res_pos[1])
        key = (distance + LOAD_PENALTY * len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


def validate_coordinates(values):
    """Validate four order coordinates.

    Args:
        values: Sequence of four values
            [restaurant_x, restaurant_y, customer_x, customer_y].

    Returns:
        list[int] of validated coordinates.

    Raises:
        ValueError: If the count is wrong or a value is out of range.
        TypeError: If a value is not an integer.
    """
    if len(values) != 4:
        raise ValueError("expected exactly 4 coordinates")
    result = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"coordinate must be an integer, got {value!r}")
        if not 0 <= value <= GRID_SIZE:
            raise ValueError(f"coordinate {value} out of range 0-{GRID_SIZE}")
        result.append(value)
    return result


def _order_store():
    """Return the global order list, creating it if missing."""
    store = globalvar.get_value("orders")
    if store is None:
        store = []
        globalvar.set_value("orders", store)
    return store


class OrderManager:
    """Creates, dispatches, and tracks orders."""

    def create_order(self, coords):
        """Create and register an order from four raw coordinates.

        Args:
            coords: [restaurant_x, restaurant_y, customer_x, customer_y].

        Returns:
            The new Order.
        """
        rx, ry, cx, cy = validate_coordinates(coords)
        order = Order((rx, ry), (cx, cy))
        _order_store().append(order)
        logger.info("Order #%d created", order.id)
        return order

    def dispatch(self, order):
        """Assign an order to the best available rider.

        Args:
            order: An unassigned Order.

        Returns:
            The rider the order was assigned to, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("No rider available for order #%d", order.id)
            return None
        order.assign_to(rider.rider_id)
        return rider

    def cancel(self, order):
        """Remove an order that could not be dispatched."""
        store = _order_store()
        if order in store and order.status == "assigned":
            return
        if order in store:
            store.remove(order)

    def all_orders(self):
        """Return all orders in creation order."""
        return list(_order_store())

    def active_orders(self):
        """Return orders that are not yet completed."""
        return [o for o in _order_store() if o.status != "completed"]

    def completed_orders(self):
        """Return completed orders."""
        return [o for o in _order_store() if o.status == "completed"]
