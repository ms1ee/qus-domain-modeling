"""Order creation, intelligent rider assignment and fleet recruitment."""

import logging

import globalvar
from config import LOAD_PENALTY, MAP_SIZE, MAX_ORDERS_PER_RIDER, NEARBY_THRESHOLD
from order_model import Order
from path_planner import PathPlanner
from rider import recruit_rider

logger = logging.getLogger(__name__)


class DispatchError(Exception):
    """Raised when an order cannot be dispatched (e.g. no rider available)."""


def _assignment_score(rider, order):
    """Return the assignment cost of giving ``order`` to ``rider``.

    Lower is better. The cost is the distance from the rider to the restaurant
    plus a load-balancing penalty for each order already assigned.
    """
    distance = PathPlanner.distance(rider.position, order.res_pos)
    return distance + LOAD_PENALTY * rider.load


def find_best_rider_for_order(order):
    """Select the best rider for an order (distance-first, load-balanced).

    Riders with spare capacity compete on the assignment score. If no rider
    is available or the closest one is farther than ``NEARBY_THRESHOLD``, a
    new rider is recruited when funds and capacity allow, and it competes too.

    Args:
        order: The Order to be dispatched.

    Returns:
        The chosen Rider, or None when no rider is available and recruitment
        is not possible.
    """
    riders = globalvar.get_value("riders", [])
    candidates = [r for r in riders if r.load < MAX_ORDERS_PER_RIDER]
    best = min(candidates, key=lambda r: _assignment_score(r, order), default=None)

    needs_new = best is None or (
        PathPlanner.distance(best.position, order.res_pos) > NEARBY_THRESHOLD
    )
    if needs_new:
        new_rider = recruit_rider()
        if new_rider is not None:
            candidates.append(new_rider)
            best = min(candidates, key=lambda r: _assignment_score(r, order))
    return best


class OrderManager:
    """Creates, assigns and tracks orders.

    Orders are stored in the global ``"orders"`` list, which keeps the full
    history including completed deliveries.
    """

    @staticmethod
    def _order_list():
        """Return the global order list, creating it if necessary."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        return orders

    def create_order(self, values):
        """Validate coordinates and create an Order.

        Args:
            values: Sequence ``[restaurant_x, restaurant_y, customer_x,
                customer_y]`` of integers in the range 0-800.

        Returns:
            The newly created Order (already stored in the order list).

        Raises:
            ValueError: If the format or range is invalid.
        """
        if len(values) != 4:
            raise ValueError("exactly four coordinates are required")
        for value in values:
            if not isinstance(value, int) or isinstance(value, bool):
                raise ValueError(f"coordinate {value!r} is not an integer")
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(f"coordinate {value} is outside 0-{MAP_SIZE}")
        order = Order((values[0], values[1]), (values[2], values[3]))
        self._order_list().append(order)
        return order

    def assign_order(self, order):
        """Assign an order to the best rider.

        Returns:
            Tuple ``(rider, is_new)``, where ``is_new`` is True if a new rider
            was recruited for this order.

        Raises:
            DispatchError: If no rider can take the order.
        """
        riders_before = len(globalvar.get_value("riders", []))
        rider = find_best_rider_for_order(order)
        if rider is None:
            raise DispatchError(
                "no rider is available and a new rider cannot be recruited "
                "(insufficient funds or fleet at capacity)"
            )
        is_new = len(globalvar.get_value("riders", [])) > riders_before
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return rider, is_new

    def submit(self, values):
        """Create and assign an order atomically.

        If assignment fails, the order is removed again so the system state
        stays consistent.

        Returns:
            Tuple ``(order, rider, is_new)``.

        Raises:
            ValueError: If the coordinates are invalid.
            DispatchError: If no rider can take the order.
        """
        order = self.create_order(values)
        try:
            rider, is_new = self.assign_order(order)
        except DispatchError:
            self._order_list().remove(order)
            raise
        return order, rider, is_new

    def list_orders(self):
        """Return all orders (including completed ones)."""
        return list(self._order_list())

    def active_orders(self):
        """Return orders that have not been completed yet."""
        return [o for o in self._order_list() if o.status != "completed"]
