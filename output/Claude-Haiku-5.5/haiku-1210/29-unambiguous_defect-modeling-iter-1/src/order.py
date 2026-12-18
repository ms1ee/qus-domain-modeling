"""Order creation, assignment and rider selection."""

import logging

import constants as C
import globalvar
from order_model import Order
from rider import recruit_rider

logger = logging.getLogger("dispatch.order")


def _riders():
    """Return the list of all riders."""
    return globalvar.get_value("riders", [])


def _manhattan(a, b):
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class OrderManager:
    """Creates orders, assigns them to riders and keeps the order history."""

    def __init__(self):
        """Create the manager with the first order id set to 1."""
        self.next_order_id = 1

    def create_order(self, coords):
        """Create an order from ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Coordinates are validated to lie within 0-800 and are snapped to the
        nearest street intersection.

        Args:
            coords: Sequence of four integers.

        Returns:
            A new Order (not yet assigned).

        Raises:
            ValueError: If the input is malformed or out of range.
        """
        if len(coords) != 4:
            raise ValueError("an order needs exactly four coordinates")
        for value in coords:
            if not isinstance(value, int) or isinstance(value, bool):
                raise ValueError("coordinates must be integers")
            if not 0 <= value <= C.MAP_SIZE:
                raise ValueError(
                    f"coordinate {value} outside range 0-{C.MAP_SIZE}")
        grid = globalvar.get_value("grid")
        restaurant = grid.snap_to_node(coords[0], coords[1])
        customer = grid.snap_to_node(coords[2], coords[3])
        if restaurant == customer:
            raise ValueError("restaurant and customer must be different")
        order = Order(restaurant, customer, self.next_order_id)
        self.next_order_id += 1
        return order

    def assign(self, order, rider):
        """Assign ``order`` to ``rider`` by appending it to the rider's list.

        Args:
            order: Order to assign.
            rider: Target Rider.

        Returns:
            The assigned order.

        Raises:
            ValueError: If the rider is already at full capacity.
        """
        if len(rider.orders) >= C.MAX_ORDERS_PER_RIDER:
            raise ValueError(f"rider {rider.rider_id} is at full capacity")
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        history = globalvar.get_value("orders")
        if history is None:
            history = []
            globalvar.set_value("orders", history)
        history.append(order)
        logger.info("order %s assigned to rider %s", order.id, rider.rider_id)
        return order


def find_best_rider_for_order(order):
    """Select the best rider for ``order`` using distance-first load balancing.

    Each candidate is scored by its Manhattan distance to the restaurant plus a
    penalty per already-queued order. A new rider is recruited when the fleet
    is below ``MIN_RIDERS`` or no rider has spare capacity, provided funds
    allow it.

    Args:
        order: The Order to be assigned.

    Returns:
        The selected Rider, or None if no rider is available and none can be
        recruited.
    """
    riders = _riders()
    available = [r for r in riders if len(r.orders) < C.MAX_ORDERS_PER_RIDER]
    if len(riders) < C.MIN_RIDERS or not available:
        new_rider = recruit_rider()
        if new_rider is not None:
            available.append(new_rider)
    if not available:
        logger.warning("no rider available for order %s", order.id)
        return None

    restaurant = order.restaurant_pos

    def score(rider):
        """Lower is better: distance first, then load, then id."""
        distance = _manhattan((rider.x, rider.y), restaurant)
        load = len(rider.orders) * C.ORDER_LOAD_PENALTY
        return (distance + load, rider.rider_id)

    return min(available, key=score)
