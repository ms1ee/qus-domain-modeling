"""Order assignment: rider selection and order management."""

import logging

import globalvar
from path_planner import PathPlanner
from rider import Rider

logger = logging.getLogger(__name__)

LOAD_PENALTY = 300
_PLANNER = PathPlanner()


def find_best_rider_for_order(order) -> Rider:
    """Select the most suitable rider for an order.

    The score is the street distance from the rider to the restaurant plus a
    load penalty for each order the rider already carries, which balances
    load among competing riders. The lowest score wins.

    Args:
        order: An ``Order`` object.

    Returns:
        The chosen ``Rider``, or None if no rider exists.
    """
    riders = globalvar.get_value("riders", [])
    best = None
    best_score = None
    for rider in riders:
        distance = _PLANNER.route_distance((rider.x, rider.y),
                                           order.restaurant_pos)
        score = distance + LOAD_PENALTY * len(rider.orders)
        if best is None or score < best_score:
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates, assigns and lists orders for the simulator."""

    def create_order(self, res_pos, cus_pos):
        """Create a new order object without assigning it.

        Args:
            res_pos: (x, y) restaurant location.
            cus_pos: (x, y) customer location.

        Returns:
            A new ``Order``.
        """
        from order_model import Order
        return Order(res_pos, cus_pos)

    def dispatch_order(self, order):
        """Assign ``order`` to the best rider and register it.

        Args:
            order: An ``Order`` object.

        Returns:
            The assigned ``Rider``, or None if no rider is available.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("No rider available for order %s", order.id)
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        globalvar.get_value("orders").append(order)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return rider

    def list_orders(self):
        """Return a copy of all registered orders."""
        return list(globalvar.get_value("orders", []))
