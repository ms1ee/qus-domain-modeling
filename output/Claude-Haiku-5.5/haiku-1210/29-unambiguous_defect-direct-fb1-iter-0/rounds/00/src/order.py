"""Order assignment and order lifecycle management."""

import logging
import math

import globalvar
from order_model import Order, validate_coordinates
from path_planner import PathPlanner
from constants import STATE_IDLE
from system import SystemManager

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Select the best rider for an order (distance-first with load balance).

    Score = route distance from the rider's current position to the
    restaurant + load penalty per already assigned order. The lowest score
    wins; ties are broken by rider ID. If no rider is idle, a new rider is
    recruited when funds and capacity allow.

    Args:
        order: The ``Order`` to assign.

    Returns:
        The selected ``Rider``.

    Raises:
        RuntimeError: If no rider exists and recruitment is impossible.
    """
    riders = globalvar.get_value("riders") or []
    if not any(r.state == STATE_IDLE for r in riders):
        recruited = SystemManager().recruit_rider()
        if recruited is not None:
            riders = globalvar.get_value("riders")
    if not riders:
        raise RuntimeError("no rider available and recruitment failed")

    planner = PathPlanner()
    penalty = int(globalvar.get_setting("load_penalty"))
    best = None
    best_key = None
    for rider in riders:
        distance = planner.path_length(rider.position, order.res_pos)
        score = distance + penalty * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Creates, assigns and reports on delivery orders."""

    def __init__(self):
        """Create the manager with its own path planner."""
        self.planner = PathPlanner()

    def create_order(self, coords):
        """Create an order from four raw coordinates and store it.

        Args:
            coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The new ``Order``.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        values = validate_coordinates(list(coords))
        order = Order(values[:2], values[2:])
        globalvar.get_value("orders").append(order)
        logger.info("Order %d created", order.id)
        return order

    def assign_order(self, order):
        """Assign an order to the best rider.

        Args:
            order: The ``Order`` to assign.

        Returns:
            Tuple ``(rider, new_rider_added)``.

        Raises:
            RuntimeError: If no rider can take the order.
        """
        before = len(globalvar.get_value("riders") or [])
        rider = find_best_rider_for_order(order)
        new_added = len(globalvar.get_value("riders") or []) > before

        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        rider.accept_pending_orders()
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider, new_added

    def discard_order(self, order):
        """Remove an order that could not be assigned from the order list."""
        orders = globalvar.get_value("orders")
        if order in orders and order.status == "pending":
            orders.remove(order)

    def route_for(self, rider, order):
        """Return the full route for a rider serving an order.

        Args:
            rider: The assigned ``Rider``.
            order: The ``Order``.

        Returns:
            Polyline of lattice points: rider -> restaurant -> customer.
        """
        start = PathPlanner.snap_point(rider.position)
        to_restaurant = self.planner.plan(start, order.res_pos)
        to_customer = self.planner.plan(order.res_pos, order.cus_pos)
        return [start] + to_restaurant + to_customer

    def estimate_ticks(self, rider, order):
        """Estimate ticks needed to deliver the order with the rider's speed.

        Args:
            rider: The assigned ``Rider``.
            order: The ``Order``.

        Returns:
            Estimated number of ticks (rounded up).
        """
        route = self.route_for(rider, order)
        distance = self.planner.route_length(route)
        speed = max(1, int(rider.speed))
        return int(math.ceil(distance / speed))

    def all_orders(self):
        """Return every order created in this session."""
        return list(globalvar.get_value("orders") or [])

    def completed_orders(self):
        """Return orders that have been completed."""
        return [o for o in self.all_orders() if o.status == "completed"]
