"""Order management: creation, rider assignment and load balancing."""

import logging
from typing import Any, Optional

from globalvar import get_value, set_value
from order_model import Order
from path_planner import PathPlanner
from rider import Rider

logger = logging.getLogger(__name__)

LOAD_PENALTY = 150
_PLANNER = PathPlanner()


def find_best_rider_for_order(order: Any) -> Optional[Rider]:
    """Select the most suitable rider for ``order``.

    The score of a rider is the Manhattan distance from its current position
    to the order's restaurant plus a load penalty per already-assigned order.
    The rider with the lowest score wins; ties are broken by rider id. This
    favours nearby riders while balancing load among competing riders.

    Args:
        order: The order to be assigned.

    Returns:
        The chosen Rider, or None if no rider currently exists.
    """
    riders = get_value("riders") or []
    best: Optional[Rider] = None
    best_key = None
    for rider in riders:
        distance = _PLANNER.manhattan(rider.position, order.restaurant)
        score = distance + LOAD_PENALTY * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    if best is not None:
        logger.debug("Order %d -> rider %d (score %s)", order.id, best.rider_id, best_key[0])
    return best


class OrderManager:
    """Creates orders, keeps the order history and assigns orders to riders.

    Attributes:
        planner: The PathPlanner used for distance calculations.
    """

    def __init__(self, planner: Optional[PathPlanner] = None) -> None:
        """Create an order manager.

        Args:
            planner: Optional PathPlanner instance; a default one is created
                when omitted.
        """
        self.planner = planner or PathPlanner()
        if get_value("orders") is None:
            set_value("orders", [])

    def create_order(self, restaurant_pos: Any, customer_pos: Any) -> Order:
        """Validate coordinates, create an order and add it to the history.

        Args:
            restaurant_pos: ``[x, y]`` of the restaurant.
            customer_pos: ``[x, y]`` of the customer.

        Returns:
            The newly created Order (status "pending").

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = Order(restaurant_pos, customer_pos)
        get_value("orders").append(order)
        return order

    def assign_order(self, order: Order) -> Optional[Rider]:
        """Assign ``order`` to the best available rider.

        Args:
            order: The order to assign.

        Returns:
            The rider that received the order, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def completed_orders(self):
        """Return the list of orders whose status is "completed"."""
        return [o for o in get_value("orders", []) if o.status == "completed"]
