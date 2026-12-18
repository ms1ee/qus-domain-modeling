"""Order management and rider assignment.

``OrderManager`` creates orders, stores them in the global order list and
attaches them to riders. ``find_best_rider_for_order`` implements the
distance-first assignment strategy with a load-balancing penalty.
"""

import logging

import config
import globalvar
from order_model import Order
from path_planner import PathPlanner, manhattan

logger = logging.getLogger(__name__)


class OrderManager:
    """Handles order creation, assignment and bookkeeping.

    Attributes:
        planner (PathPlanner): Path planner used for route estimation.
    """

    def __init__(self):
        self.planner = PathPlanner()

    @property
    def orders(self):
        """list[Order]: All orders known to the system."""
        return globalvar.get_value("orders", [])

    @property
    def order_counter(self):
        """int: Number of orders created so far."""
        return len(self.orders)

    def create_order(self, res_pos, cus_pos):
        """Create an order and register it in the global order list.

        Args:
            res_pos (sequence[int]): Restaurant ``[x, y]``.
            cus_pos (sequence[int]): Customer ``[x, y]``.

        Returns:
            Order: The newly created order.

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        logger.info("Created order %s", order.id)
        return order

    def discard_order(self, order):
        """Remove an order that could not be dispatched."""
        if order in self.orders:
            self.orders.remove(order)
            logger.info("Discarded order %s", order.id)

    def assign_order(self, order, rider):
        """Attach an order to a rider and estimate its route.

        The order is appended to ``rider.orders``; the rider starts moving on
        its next tick.

        Args:
            order (Order): Order to assign.
            rider (Rider): Chosen rider.

        Returns:
            list[tuple[int, int]]: Planned waypoints from the rider's current
            position through the restaurant to the customer.
        """
        occupied = {
            r.position() for r in globalvar.get_value("riders", [])
            if r is not rider and r.state == 0
        }
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        start = rider.position()
        route = self.planner.plan_route(
            start, [order.res_pos, order.cus_pos], occupied)
        order.distance = self.planner.path_length(start, route)
        logger.info("Order %s assigned to rider %s (distance %s)",
                    order.id, rider.rider_id, order.distance)
        return route


def find_best_rider_for_order(order):
    """Select the most suitable rider for an order.

    The cost of a rider is its Manhattan distance to the restaurant plus a
    load penalty per order already held. Riders at their order capacity are
    skipped. Ties are broken by rider ID.

    Args:
        order (Order): The order to dispatch.

    Returns:
        Rider | None: The chosen rider, or None if no rider can take the order.
    """
    riders = globalvar.get_value("riders", [])
    best_rider = None
    best_key = None
    for rider in riders:
        if len(rider.orders) >= config.MAX_ORDERS_PER_RIDER:
            continue
        distance = manhattan(rider.position(), order.res_pos)
        key = (distance + config.LOAD_PENALTY * len(rider.orders),
               rider.rider_id)
        if best_key is None or key < best_key:
            best_key = key
            best_rider = rider
    return best_rider
