"""Order assignment and order management.

Assignment strategy: the closest rider is preferred. Each order already
held by a rider adds a load penalty, so busy riders are only chosen when
they are substantially closer, which balances the workload.
"""

import logging

import globalvar
from order_model import Order
from path_planner import MAP_SIZE, manhattan

logger = logging.getLogger(__name__)

LOAD_PENALTY = 200


def find_best_rider_for_order(order):
    """Choose the best rider for an order.

    Score = distance from rider to restaurant + LOAD_PENALTY * number of
    orders already held. The lowest score wins; ties go to the lower ID.

    Args:
        order: The order needing a rider.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders", [])
    if not riders:
        return None

    def score(rider):
        distance = manhattan(rider.position, order.res_pos)
        return (distance + LOAD_PENALTY * len(rider.orders), rider.rider_id)

    return min(riders, key=score)


class OrderManager:
    """Creates, assigns and tracks orders."""

    def __init__(self):
        """Initialise the manager with an empty settlement queue."""
        self._unsettled = []

    def create_order(self, coords):
        """Validate coordinates and create a new order.

        Args:
            coords: Sequence ``[restaurant_x, restaurant_y, customer_x,
                customer_y]`` of integers in 0-800.

        Returns:
            The newly created Order.

        Raises:
            ValueError: If the format or range is invalid.
        """
        if len(coords) != 4:
            raise ValueError("An order needs exactly 4 coordinates.")
        values = []
        for value in coords:
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"Coordinate {value!r} is not an integer.")
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(f"Coordinate {value} is outside 0-{MAP_SIZE}.")
            values.append(value)
        order = Order((values[0], values[1]), (values[2], values[3]))
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        orders.append(order)
        self._unsettled.append(order)
        logger.info("Order #%s created: %s -> %s", order.id,
                    order.res_pos, order.cus_pos)
        return order

    def assign(self, order):
        """Assign an order to the best available rider.

        Args:
            order: Order to assign.

        Returns:
            The rider that received the order, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        logger.info("Order #%s assigned to rider #%s", order.id, rider.rider_id)
        return rider

    def collect_completed(self):
        """Return newly completed orders that have not been settled yet.

        Returns:
            List of Orders now marked as settled.
        """
        finished = [o for o in self._unsettled if o.status == "completed"]
        for order in finished:
            order.settled = True
        self._unsettled = [o for o in self._unsettled if not o.settled]
        return finished

    def active_orders(self):
        """Return orders that have not been completed yet."""
        return [o for o in self.all_orders() if o.status != "completed"]

    @staticmethod
    def all_orders():
        """Return every order created in this session."""
        return list(globalvar.get_value("orders", []))

    @staticmethod
    def get_order(order_id):
        """Return the order with the given ID, or None.

        Args:
            order_id: Order identifier.
        """
        return next((o for o in OrderManager.all_orders() if o.id == order_id), None)
